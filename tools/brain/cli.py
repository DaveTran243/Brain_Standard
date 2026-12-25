"""The brain command line. Each command is a thin wrapper around a module; parameters come from configuration."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from . import assistant, checks, drive, gates, intake, kg, kgcore, metrics, migrate, notes, reading, scripts, search, thinking
from .config import Brain, BrainError, defaults, find_root, merge, open_brain

step = thinking.step


def print_findings(errors: list[str], warnings: list[str]) -> None:
    if errors:
        print(f"Errors ({len(errors)}):")
        for e in errors:
            print(f"  - {e}")
    if warnings:
        print(f"Warnings ({len(warnings)}):")
        for w in warnings:
            print(f"  - {w}")
    if not errors and not warnings:
        print("Vault is clean.")


def think_findings(brain: Brain, errors: list[str], warnings: list[str]) -> None:
    """One thinking step per trust gate G1–G4 and per lane, always, with what it holds and what was found there; then
    one per rule family that belongs to neither (FM, VR…)."""
    fam: dict[str, list[int]] = {}
    for i, group in enumerate((errors, warnings)):
        for f in group:
            fam.setdefault(checks.family(f), [0, 0])[i] += 1
    cov = checks.coverage(brain)

    def found(codes) -> tuple[int, int, str]:
        e = sum(fam.get(c, [0, 0])[0] for c in codes)
        w = sum(fam.get(c, [0, 0])[1] for c in codes)
        return e, w, "fail" if e else ("warn" if w else "ok")

    for gate in thinking.GATES:
        e, w, status = found([c for c, g in checks.RULE_GATE.items() if g == gate])
        step(f"Gate {gate}", f"{cov[gate]} · {e} error(s), {w} warning(s)", status, gate=gate)
    for lane in thinking.LANES:
        codes = [c for c, ln in checks.RULE_LANE.items() if ln == lane and c not in checks.RULE_GATE]
        e, w, status = found(codes)
        step(f"Lane {lane}", f"{cov[lane]} · {e} error(s), {w} warning(s)" + (f" ({', '.join(codes)})" if codes else ""),
             status, lane=lane)
    for code, (e, w) in sorted(fam.items()):
        if code not in checks.RULE_GATE and code not in checks.RULE_LANE:
            step(f"Rules {thinking.clean(code, 6)}", f"{e} error(s), {w} warning(s)", "fail" if e else "warn")


# ---------------------------------------------------------------- commands

def cmd_capture(brain: Brain, a) -> int:
    print(f"Captured to Inbox: {intake.capture(brain, ' '.join(a.text), a.channel)}")
    return 0


def cmd_submit(brain: Brain, a) -> int:
    s = intake.submit(brain, Path(a.file))
    if s.warning:
        print("Warning: " + s.warning)
    if s.outcome == gates.REJECT:
        print(f"G1 rejected {Path(a.file).name} (grade {s.grade}). Logged to {brain.cfg['paths']['rejected_log']}; "
              "not added to the Inbox.")
        return 3
    print(f"G1 passed: {s.title} · grade {s.grade} · may go up to {brain.gates['reach_names'][s.outcome]}.")
    return 0


def cmd_check(brain: Brain, a) -> int:
    step("Walk the vault", f"every lane under {brain.cfg['brain']['vault']}/, files starting with "
         f"{brain.cfg['files']['template_prefix']} skipped")
    errors, warnings = checks.check(brain)
    step("Apply the rules and gates G1–G4", f"{len(errors)} error(s), {len(warnings)} warning(s)",
         "fail" if errors else ("warn" if warnings else "ok"))
    think_findings(brain, errors, warnings)
    thinking.outcome("vault is clean" if not errors and not warnings else f"{len(errors)} errors · {len(warnings)} warnings",
                     "fail" if errors else ("warn" if warnings else "ok"))
    print_findings(errors, warnings)
    for h in checks.hints(brain):             # reminders after the result: not warnings, the exit code does not change
        print(f"Note: {h}")
    return 1 if errors else 0


def cmd_turn(brain: Brain, a) -> int:
    types = brain.cfg["turn"]["types"]
    step("Check the turn type", f"{thinking.clean(a.type, 12)}: one of {', '.join(types)}",
         "ok" if a.type in types else "fail")
    if a.type not in types:
        raise BrainError(f"Turn type must be one of: {', '.join(types)}.")
    summary = " ".join(" ".join(a.summary).split())
    step("Read the summary", f"{len(summary.split())} words, one line")
    if not summary:
        raise BrainError("A one-line summary of the turn is required.")
    errors, warnings = checks.check(brain)
    step("Check the vault before closing", f"{len(errors)} error(s), {len(warnings)} warning(s)",
         "fail" if errors else ("warn" if warnings else "ok"))
    if errors and brain.gates["strict"]:
        step("Strict gates decide", "a turn never closes over errors: fix them, then close again", "fail")
        print_findings(errors, [])
        raise BrainError(f"Turn not closed: fix {len(errors)} error(s), then run brain turn again.", code=1)
    notes.append(brain.path("turn_log"), f"- [{brain.stamp}] {a.type} · {summary}\n",
                 brain.cfg["files"]["turn_log_header"])
    step("Write the turn log", f"one line in {brain.rel(brain.path('turn_log'))}")
    thinking.outcome(f"turn closed · {a.type}")
    print(f"Brain: {a.type} · {summary}")
    if warnings:
        print(f"({len(warnings)} warning(s), see brain check)")
    return 0


def cmd_weekly(brain: Brain, a) -> int:
    step("Read the lanes", "projects, next actions, the Inbox, agent items, turns, knowledge notes")
    m = metrics.measure(brain)
    step("Measure the Inbox", f"{m['inbox']} item(s), oldest {m['inbox_oldest_days']} day(s)", lane="inbox")
    step("Measure gate G1", f"{m['rejected']} rejected this week, {m['incomplete_records_pct']}% of agent items with an "
         "incomplete record", "warn" if m["incomplete_records_pct"] else "ok", gate="G1")
    step("Measure the action lane", f"{m['projects_active']} active project(s), {m['next_open']} open / {m['next_done']} "
         f"done next actions, {m['assigned_open']} assigned open", lane="action")
    step("Measure the knowledge lane", f"{m['permanent_new']} new permanent note(s), {m['fleeting_old']} old fleeting, "
         f"{m['past_valid_until']} past valid_until", "warn" if m["fleeting_old"] or m["past_valid_until"] else "ok",
         lane="knowledge")
    step("Measure, never forbid", f"week {m['week']}: {len(m)} measures, no limit enforced", "info")
    text = metrics.render(brain, m)
    print(text)
    if a.save:
        target = brain.path("weekly") / f"{m['week']}.md"
        notes.write(target, brain.cfg["files"]["weekly_title"].format(week=m["week"]) + text)
        step("Save the review", brain.rel(target))
        print(f"Saved {brain.rel(target)}")
    thinking.outcome(f"Weekly Review {m['week']}" + (" saved" if a.save else ""))
    return 0


def cmd_assign(brain: Brain, a) -> int:
    agent = os.environ.get("BRAIN_ACTOR", "").lower() == "agent"
    step("Who is assigning?", "an agent: refused, it never assigns itself work" if agent else "the owner", 
         "fail" if agent else "ok")
    if agent:
        raise BrainError(f"Only the brain's owner assigns tasks to {brain.assistant['name']}. Suggest the task worth "
                         "assigning; the owner runs brain assign.", code=1)
    text = assistant.assign(brain, a.match, a.level)
    print(f"Assigned to {brain.assistant['name']} ({a.level}): {text}")
    return 0


def check_level(brain: Brain, level: str | None) -> None:
    levels = brain.assistant["levels"]
    if level is not None and level not in levels:
        raise BrainError(f"Level must be one of: {', '.join(levels)}.")


def cmd_assigned(brain: Brain, a) -> int:
    check_level(brain, a.level)
    step("Read Next Actions", f"look for {brain.assistant['label']}:<level> labels", lane="action")
    open_ = assistant.open_up_to(brain, a.level)
    step("Keep the open ones within the ceiling", f"{len(open_)} open at level {a.level or 'any'} or below", lane="action")
    thinking.outcome(f"{len(open_)} assigned task(s)")
    if not open_:
        suffix = f" at level {a.level} or below." if a.level else "."
        print(f"Nothing is assigned to {brain.assistant['name']}{suffix}")
    for n, task in enumerate(open_, 1):
        print(f"{n} · {task.level} · {task.text}")
    return 0


def cmd_report(brain: Brain, a) -> int:
    check_level(brain, a.level)
    ref, words = a.number, list(a.result)
    if a.id:   # --id=<id> takes an id that argparse would read as an option, e.g. one that starts with "-"
        if ref:
            words.insert(0, ref)
        ref = a.id
    elif not ref:
        raise BrainError("Give the task's position or id: brain report <n or id> \"result\", or brain report --id=<id> \"result\".")
    task = assistant.report(brain, ref, " ".join(words), a.level)
    print(f"Done: {task}. The result is in the Inbox for clarifying.")
    return 0


def cmd_kg(brain: Brain, a) -> int:
    if a.sub == "build":
        step("Find the documents", f"kinds {', '.join(brain.cfg['kg']['kinds'])}; the Inbox is never read", lane="knowledge")
        r = kg.build(brain, full=a.full, use_llm=True if a.llm else (False if a.no_llm else None))
        step("Read what changed", f"{r['changed']} of {r['documents']} documents read again, {r['removed']} removed"
             + (" (full rebuild)" if a.full else ""), lane="knowledge")
        step("Extract triples", ("with the LLM" if r["llm"] else "with the rules only")
             + (f"; {r['llm_errors']} failed at the LLM and kept their rule triples" if r["llm_errors"] else ""),
             "warn" if r["llm_errors"] else "ok", lane="knowledge")
        step("Infer and save", f"{r['triples']} triples, {r['inferred']} inferred", lane="knowledge")
        thinking.outcome(f"{r['triples']} triples")
        print(f"Knowledge graph: {r['triples']} triples (+{r['inferred']} inferred) from {r['documents']} documents; "
              f"{r['changed']} read again, {r['removed']} removed" + (" · with the LLM" if r["llm"] else " · rules only"))
        if r["llm_errors"]:
            print(f"  {r['llm_errors']} documents failed at the LLM and kept their rule triples; run again later.")
    elif a.sub == "ask":
        question = " ".join(a.question)
        step("Read the question", f"{len(question.split())} words")
        seeds, facts = kg.ask(brain, question, a.max, a.hops)
        step("Find the entities it names", f"{len(seeds)} seed(s): " + ", ".join(thinking.clean(x, 24) for x in seeds[:6])
             if seeds else "none matched the graph", "ok" if seeds else "warn", lane="knowledge")
        trust: dict[str, int] = {}
        for t in facts:
            trust[str(t.get("trust") or "?")] = trust.get(str(t.get("trust") or "?"), 0) + 1
        step("Walk the graph", f"{a.hops or brain.cfg['kg']['hops']} hop(s), {len(facts)} fact(s) kept, at most "
             f"{a.max or brain.cfg['kg']['max_facts']}", lane="knowledge")
        if facts:
            step("Weigh the trust", " · ".join(f"{thinking.clean(k, 12)} {v}" for k, v in sorted(trust.items()))
                 + "; unverified and agent facts are leads, not facts", "info", lane="knowledge")
        thinking.outcome(f"{len(facts)} fact(s)" if facts else "the graph holds nothing about that", "ok" if facts else "warn")
        if not facts:
            print("The graph holds nothing about that yet." + ("" if kg.load(brain) else " Build it first: brain kg build"))
            return 0
        print(f"About: {', '.join(seeds)}")
        for t in facts:
            print(f"  {kgcore.fact_line(t)}")
    elif a.sub == "stats":
        st = kg.stats(brain)
        print(f"{st['triples']} triples · {st['entities']} entities · {st['components']} islands · built {st['built'] or 'never'}")
        print("  by kind:  " + ", ".join(f"{k} {n}" for k, n in st["by_kind"].items()))
        print("  by trust: " + ", ".join(f"{k} {n}" for k, n in st["by_trust"].items()))
        print("  hubs:     " + ", ".join(st["top"]))
    elif a.sub == "suggest":
        found = kg.suggest(brain, a.max)
        step("Look for gaps", f"{len(found)} suggestion(s); none is written anywhere, the owner vets them", lane="knowledge")
        if not found:
            print("No suggestions: the graph has no gaps it can see." + ("" if kg.load(brain) else " Build it first: brain kg build"))
            return 0
        print("Suggestions from the graph. None is written anywhere; vet them first (docs/design-suggestions.md).")
        for i, sg in enumerate(found, 1):
            print(f"  {i:>2}. [{sg['kind']}] {sg['text']}\n      why: {sg['evidence']}")
    elif a.sub == "remember":
        step("Read the turn", f"the owner's words: {len((a.prompt or '').split())} words; summary: "
             f"{len((a.summary or '').split())} words")
        step("Keep the trust apart", "the owner's words are trusted as owner; the agent's summary only as agent", "info")
        n = kg.remember(brain, a.prompt or "", a.session or "", [a.summary] if a.summary else [])
        step("Fold it into the graph", f"{n} memory triple(s) added", lane="knowledge")
        thinking.outcome(f"{n} memory triples")
        print(f"Remembered: {n} memory triples added to the knowledge graph.")
    elif a.sub == "import":
        root = Path(a.path or brain.cfg["kg"].get("import_root") or "")
        if not str(a.path or brain.cfg["kg"].get("import_root") or "").strip():
            raise BrainError("Say which folder to import: brain kg import <folder>, or set [kg] import_root.", code=1)
        step("Find the graphs", f"folders with nodes.jsonl under {root.as_posix()}"
             + (f", only {', '.join(a.only)}" if a.only else ""), lane="knowledge")
        try:
            r = kg.import_graphs(brain, root, a.only)
        except FileNotFoundError as e:
            raise BrainError(str(e), code=1) from e
        step("Keep the skeleton", f"{len(r['dropped_types'])} node type(s) left out ([kg] import_drop_types)", "info",
             lane="knowledge")
        for name, g in r["graphs"].items():
            step(f"Copy {name}", f"{g['kept']} of {g['nodes']} nodes, {g['triples']} triples", lane="knowledge")
        step("Join the graphs", f"{r['bridges']} bridge triple(s)", lane="knowledge")
        step("Save", f"{r['triples']} external triples, trust system; notes and memory untouched", lane="knowledge")
        thinking.outcome(f"{r['triples']} external triples")
        print(f"Imported {r['triples']} triples from {len(r['graphs'])} graph(s) ({r['bridges']} bridges) as kind "
              "external, trust system. Import again to refresh them.")
        for name, g in r["graphs"].items():
            print(f"  {name}: {g['kept']}/{g['nodes']} nodes → {g['triples']} triples")
    elif a.sub == "export":
        print(f"Wrote {kg.export(brain, Path(a.path))} triples to {a.path} (ai-knowledge-graph's JSON shape).")
    elif a.sub == "drive":
        if not drive.enabled(brain):
            raise BrainError("The platform map is off: set [drive] enabled = true and root in brain.toml.", code=1)
        r = drive.scan(brain, full=a.full)
        step("Scan the platform root", f"{r['folders']} folders, {r['files']} files; {r['read']} read again, "
             f"{r['removed']} gone", lane="files")
        print(f"Platform map of {drive.root(brain)}: {r['folders']} folders, {r['files']} files ({r['datasets']} "
              f"datasets counted as one node each), {r['triples']} triples; {r['read']} folders read again, "
              f"{r['removed']} gone.")
    elif a.sub == "draw":
        from . import drawing
        n = drawing.write(brain, Path(a.path), with_files=a.files, with_knowledge=not a.no_knowledge,
                          fragment=a.fragment)
        print(f"Wrote the graph ({n} nodes) to {a.path}. Open it in a browser.")
    return 0


def cmd_dashboard(brain: Brain, a) -> int:
    from . import dashboard
    if a.json:
        print(json.dumps(dashboard.collect(brain), ensure_ascii=False, indent=1, default=str))
        return 0
    dashboard.serve(brain, host=a.host, port=a.port, open_browser=a.open)
    return 0


def _actor_by(a) -> str:
    return a.by or ("agent" if os.environ.get("BRAIN_ACTOR", "").lower() == "agent" else "owner")


def cmd_script(brain: Brain, a) -> int:
    """The script library (ADR-21): every AI-generated script kept on disk, by topic, one file per OS."""
    if not scripts.settings(brain)["enabled"]:
        raise BrainError("The script library is off: set [scripts] enabled = true in brain.toml.", code=1)
    if a.sub in ("add", "save"):
        if a.sub == "save" or a.file == "-":
            data = sys.stdin.buffer.read()
            source = a.filename or (f"{a.name or 'script'}.{a.os}.{a.ext.lstrip('.')}" if a.os and a.ext
                                     else f"{a.name or 'script'}.{(a.ext or 'sh').lstrip('.')}")
        else:
            f = Path(a.file)
            if not f.is_file():
                raise BrainError(f"No file {a.file}.")
            data, source = f.read_bytes(), f.name
        if not data.strip():
            raise BrainError("The script is empty.")
        origin = a.origin if a.origin is not None else (
            str(Path(a.file).resolve()) if a.sub == "add" and a.file != "-" else "")
        r = scripts.add(brain, data, source, name=a.name or "", os_name=a.os or "", topic=a.topic or "",
                        purpose=a.purpose or "", prompt=a.prompt or "", by=_actor_by(a),
                        origin="" if origin == "-" else origin, replace=a.replace)
        if a.json:
            print(json.dumps(r, ensure_ascii=False, indent=1))
            return 0
        how = "" if r["classified"] < 0 else (" (topic chosen by keywords)" if r["classified"] else
                                               " (no topic matched: move it later with brain script move)")
        verb = {"add": "Saved", "replace": "Replaced", "same": "Already saved"}[r["action"]]
        print(f"{verb} {r['path']} · {r['os']} · topic {r['topic']}{how}. Manifest: {r['manifest']}")
        if r["missing"]:
            print(f"Still missing: {', '.join(r['missing'])}. Write those variants with brain script add, or set "
                  f"not_applicable in the manifest with a reason.")
        return 0
    if a.sub == "list":
        rows = scripts.listing(brain, a.topic or "", a.os or "", " ".join(a.query or []))
        if a.json:
            print(json.dumps(rows, ensure_ascii=False, indent=1))
            return 0
        if not rows:
            print("No scripts match." if (a.topic or a.os or a.query) else
                  "The script library is empty. Save one with brain script add <file>.")
            return 0
        oss = scripts.os_names(brain)
        any_os = scripts.settings(brain)["any_os"]
        print(f"{'topic':<22} {'script':<28} " + " ".join(f"{o:<7}" for o in oss) + " purpose")
        for r in rows:
            cells = []
            for o in oss:
                cells.append("yes" if o in r["os"] or any_os in r["os"] else ("n/a" if o in r["not_applicable"] else "—"))
            print(f"{r['topic']:<22} {r['name']:<28} " + " ".join(f"{c:<7}" for c in cells) + f" {r['purpose'][:60]}")
        return 0
    if a.sub == "topics":
        lib = scripts.library(brain)
        for t in scripts.topics(brain).values():
            n = sum(1 for f in (lib / t.folder_name).glob("*.md")) if (lib / t.folder_name).is_dir() else 0
            print(f"{t.folder_name:<24} {n:>3} scripts   {', '.join(t.keywords[:10])}")
        return 0
    if a.sub == "sync":
        done = scripts.sync(brain, _actor_by(a))
        print("\n".join(done) if done else "Every script is recorded and every manifest is current.")
        return 0
    if a.sub == "move":
        print(scripts.move(brain, a.name, a.topic))
        return 0
    if a.sub == "graph":
        docs = scripts.documents(brain)
        if a.json:
            print(json.dumps([{k: v for k, v in d.items() if k != "path"} for d in docs], ensure_ascii=False, indent=1))
            return 0
        for d in docs:
            print(d["title"])
            for p, o in d["relations"]:
                print(f"  → {p} → {o}")
        if not docs:
            print("The script library is empty.")
        return 0
    return 2


def cmd_where(brain: Brain, a) -> int:
    if not drive.enabled(brain):
        raise BrainError("The platform map is off: set [drive] enabled = true and root in brain.toml.", code=1)
    if not brain.path("drive_graph").is_file():
        raise BrainError("The platform map is empty. Build it first: brain kg drive", code=1)
    step("Read the map before the disk", "the platform map answers; no folder is opened", lane="files")
    hits = drive.where(brain, " ".join(a.query), a.max)
    step("Rank the places", f"{len(hits)} match(es)", "ok" if hits else "warn", lane="files")
    if a.json:
        print(json.dumps(hits, ensure_ascii=False, indent=1))
    elif not hits:
        print("Nothing on the platform root matches that. Try other words, or brain kg drive if it was just written.")
    for h in ([] if a.json else hits):
        print(f"  {h['score']:>2}  {drive.line(h)}")
    return 0


def cmd_search(brain: Brain, a) -> int:
    query = " ".join(a.query)
    q = search.terms(query)
    step("Fold the query", f"{len(q)} term(s), diacritics folded, so 'cafe' finds 'café'")
    step("Bring the index up to date", "only notes that changed are read again; the Inbox and _ files are skipped")
    res = search.search(brain, query, a.max)
    step("Score the sections with BM25", f"{res['sections']} section(s) searched, {len(res['results'])} kept")
    if res["found"]:
        lanes: dict[str, int] = {}
        for r in res["results"]:
            lanes[r["lane"]] = lanes.get(r["lane"], 0) + 1
        unv = sum(1 for r in res["results"] if r["unverified"])
        exp = sum(1 for r in res["results"] if r["expired"])
        for big in thinking.LANES:
            hits = [r for r in res["results"] if thinking.LANE_OF.get(r["lane"]) == big]
            if hits:
                step(f"Found in the {big} lane", f"{len(hits)} section(s): " + ", ".join(
                     f"{thinking.clean(k, 16)} {v}" for k, v in lanes.items() if thinking.LANE_OF.get(k) == big), lane=big)
        step("Flag the trust", ", ".join(f"{thinking.clean(k, 16)} {v}" for k, v in lanes.items())
             + f"; {unv} unverified, {exp} expired", "warn" if unv or exp else "ok")
        step("Answer from the notes", "cite each as path:line; best result first", "info")
    else:
        step("Decide", "nothing covers the query: say so rather than guess", "warn")
    thinking.outcome(f"{len(res['results'])} result(s)" if res["found"] else "not found", "ok" if res["found"] else "warn")
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=1))
    elif a.agent or os.environ.get("BRAIN_ACTOR", "").lower() == "agent":
        print(search.for_agent(brain, res))
    elif not res["found"]:
        print(f"Nothing in the vault covers \"{query}\" ({res['sections']} sections searched). "
              "Try other words; the Inbox and files starting with _ are not searched.")
    else:
        for i, r in enumerate(res["results"], 1):
            where = r["title"] + (f" › {r['heading']}" if r["heading"] else "")
            print(f"{i:>2}. {r['path']}:{r['line']}  [{search.flags(r)}]  {r['score']:.2f}\n    {where}\n    {r['snippet']}")
    return 0


def cmd_index(brain: Brain, a) -> int:
    r = search.update(brain, rebuild=a.rebuild)
    step("Index the notes", f"{r['files']} notes, {r['sections']} sections; {r['read']} read again, {r['removed']} gone")
    where = brain.rel(r["path"]) if r["path"].is_relative_to(brain.vault) else r["path"].relative_to(brain.root).as_posix()
    print(f"Search index: {r['files']} notes, {r['sections']} sections; {r['read']} read again, {r['removed']} gone."
          + (f" Saved to {where}." if r["saved"] else " Could not write the index file; search works from memory."))
    return 0


def cmd_read(brain: Brain, a) -> int:
    step("Check the path", "inside the vault, a Markdown note, no link leading out")
    r = reading.read_note(brain, a.path, a.start, a.lines)
    step("Read the lines", f"{r['path']} lines {r['from']}–{r['to']} of {r['total']}, numbered to cite as path:line",
         lane=thinking.LANE_OF.get(search.lane_of(brain, r["path"])))
    thinking.outcome(f"{r['to'] - r['from'] + 1} line(s)")
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=1))
        return 0
    print(f"{r['path']} · lines {r['from']}–{r['to']} of {r['total']}")
    print("\n".join(r["lines"]))
    if r["to"] < r["total"]:
        print(f"… more: brain read \"{r['path']}\" --from {r['to'] + 1}")
    return 0


def cmd_cite_check(brain: Brain, a) -> int:
    if a.text is not None:
        text = a.text
    elif a.file and a.file != "-":
        text = Path(a.file).read_text(encoding="utf-8")
    else:
        text = sys.stdin.read()
    step("Find the citations", "every path:line and the quote written after it")
    r = reading.cite_check(brain, text)
    for row in r["rows"][:12]:
        step(f"Check {thinking.clean(row['path'], 40)}:{row['line']}", row["status"] + (f" · {row['why']}" if row["why"] else ""),
             "ok" if row["status"] == "ok" else "fail")
    step("Verdict", f"{r['ok']} of {r['citations']} citation(s) check out", "ok" if not r["broken"] else "warn")
    thinking.outcome(f"{r['ok']}/{r['citations']} citations ok", "ok" if not r["broken"] else "warn")
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=1))
    elif not r["citations"]:
        print("No citations found. Cite notes as path:line, e.g. 30-Knowledge/permanent/note.md:12 \"the words\".")
    else:
        for row in r["rows"]:
            mark = "ok  " if row["status"] == "ok" else row["status"].upper()
            where = f"{row['path']}:{row['line']}" + (f"-{row['end']}" if row["end"] != row["line"] else "")
            print(f"  {mark} {where}" + (f" · {row['why']}" if row["why"] else ""))
        print(f"{r['ok']} of {r['citations']} citations check out.")
    agent = os.environ.get("BRAIN_ACTOR", "").lower() == "agent"
    return 1 if r["broken"] and not agent and not a.json else 0


def cmd_eval(brain: Brain, a) -> int:
    if a.compare:
        rows = search.compare(brain, a.k)
        if a.json:
            print(json.dumps(rows, ensure_ascii=False, indent=1))
            return 0
        if not search.questions(brain):
            print(f"No questions yet in vault/{search.settings(brain)['questions']}; the owner writes them.")
            return 1
        base = rows[0]["recall"]
        for r in rows:
            keep = "" if r["variant"] == "bm25" else ("  keep" if (r["recall"] or 0) >= (base or 0) else "  drop: lower recall")
            print(f"  {r['variant']:<14} recall {r['recall']:.3f} · MRR {r['mrr']:.3f}  {r['settings'] or ''}{keep}")
        print("Turn a signal on in brain.toml ([search] recency_weight, graph_weight) only where it says keep.")
        return 0
    r = search.evaluate(brain, a.k)
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=1))
        return 0
    if not r["questions"]:
        print(f"No questions yet. The owner writes them in vault/{r['file']} (lines like "
              "'- question → path/to/note.md'); an AI never does.")
        return 1
    for row in r["rows"]:
        mark = "ok  " if row["ok"] else "MISS"
        got = "not found" if row["rank"] is None and not row["got"] else (f"rank {row['rank']}" if row["rank"]
                                                                           else "top: " + ", ".join(row["got"]))
        want = ", ".join(row["want"]) or "none"
        print(f"  {mark} line {row['line']:>3} · {row['question']}\n         want {want} · {got}")
    if r["answerable"]:
        print(f"recall@{r['k']} {r['recall']:.3f} · MRR {r['mrr']:.3f} · {r['answerable']} questions with an answer")
    if r["unanswerable"]:
        print(f"Not in the brain: search said not found to {r['said_not_found']} of {r['unanswerable']}")
    return 0


def _hook_state(brain: Brain, session: str) -> Path:
    safe = "".join(c for c in (session or "default") if c.isalnum() or c in "-_")[:80] or "default"
    return brain.path("hook_state") / f"{safe}.json"


def cmd_hook(brain: Brain, a) -> int:
    """For agent platforms with turn hooks (Claude Code): read the graph before, remember the turn after.
    Reads the hook event as JSON on stdin; never fails the agent's turn."""
    try:
        event = json.loads(sys.stdin.read() or "{}")
    except ValueError:
        event = {}
    cfg, session = brain.cfg["kg"], str(event.get("session_id") or "")
    try:
        if a.event == "prompt":
            text = str(event.get("prompt") or "").strip()
            step("Remember the prompt for the stop hook", f"{len(text.split())} words, session "
                 f"{thinking.clean(session[:8], 8) or 'default'}")
            notes.write(_hook_state(brain, session), json.dumps({"stamp": brain.stamp, "prompt": text},
                                                                ensure_ascii=False) + "\n")
            if cfg["enabled"] and cfg["read_on_prompt"] and text:
                ctx = kg.context(brain, text)
                step("Read the knowledge graph before the answer", f"{max(0, len(ctx.splitlines()) - 1)} fact(s) handed "
                     "to the agent" if ctx else "nothing in the graph about it", "ok" if ctx else "info", lane="knowledge")
                if ctx:
                    print(ctx)
            dcfg = brain.cfg["drive"]
            if drive.enabled(brain) and dcfg["read_on_prompt"] and text:
                ctx = drive.context(brain, text)
                if ctx:
                    print(ctx)
        elif a.event == "script":
            # PostToolUse after Write/Edit: a script an agent wrote is filed into the library (ADR-21).
            ti = event.get("tool_input") or {}
            target = str(ti.get("file_path") or ti.get("path") or "").strip()
            if target and scripts.settings(brain)["enabled"]:
                p = Path(target)
                if not p.is_absolute():
                    p = Path(str(event.get("cwd") or brain.root)) / p
                msg = scripts.capture(brain, p, by=str(event.get("agent") or "claude-code"))
                if msg:
                    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse",
                                                             "additionalContext": f"[Brain Scripts] {msg}"}}))
        elif a.event == "stop":
            f = _hook_state(brain, session)
            if cfg["enabled"] and cfg["update_on_stop"] and f.is_file():
                st = json.loads(notes.read(f))
                if not st.get("remembered"):
                    n = kg.remember(brain, st.get("prompt", ""), session, kg.summaries_since(brain, st["stamp"]))
                    step("Fold the turn into the graph", f"{n} memory triple(s) added", lane="knowledge")
                    notes.write(f, json.dumps({**st, "remembered": True}, ensure_ascii=False) + "\n")
            if drive.enabled(brain) and brain.cfg["drive"]["update_on_stop"]:
                drive.scan(brain)
    except Exception as e:  # noqa: BLE001 - a broken graph must not stop the conversation
        print(f"brain hook {a.event}: {type(e).__name__}: {e}", file=sys.stderr)
    return 0


def cmd_thinking(brain: Brain, a) -> int:
    """Replay the thinking log: how each recent flow went, step by step. --follow keeps printing new flows."""
    import time
    seen = 0
    if a.gate and a.gate.upper() not in thinking.GATES:
        raise BrainError(f"--gate must be one of: {', '.join(thinking.GATES)}.")
    if a.lane and a.lane.lower() not in thinking.LANES:
        raise BrainError(f"--lane must be one of: {', '.join(thinking.LANES)}.")
    gate, lane = (a.gate or "").upper() or None, (a.lane or "").lower() or None

    def pick(recs):
        if not gate and not lane:
            return recs
        return [thinking.only(r, gate, lane) for r in recs if thinking.touches(r, gate, lane)]

    recs = pick(thinking.read_log(brain.root, brain.cfg, None, a.flow))
    last = a.last or thinking.settings(brain.cfg)["replay_runs"]
    if a.json:
        print(json.dumps(recs[-last:], ensure_ascii=False, indent=1))
        return 0
    if not recs and not a.follow:
        if gate or lane:
            print(f"No flow in the thinking log went through {' and '.join(x for x in (gate, lane) if x)} yet.")
        else:
            print("Nothing in the thinking log yet. Every brain command adds its steps to it; run one, or add --think "
                  "to watch it live.")
        return 0
    for rec in recs[-last:]:
        print(thinking.render_record(rec))
    seen = len(recs)
    if not a.follow:
        return 0
    try:
        while True:
            time.sleep(1)
            recs = pick(thinking.read_log(brain.root, brain.cfg, None, a.flow))
            if len(recs) < seen:   # the log was trimmed
                seen = 0
            for rec in recs[seen:]:
                print(thinking.render_record(rec), flush=True)
            seen = len(recs)
    except KeyboardInterrupt:
        return 0


def cmd_migrate(root: Path, a) -> int:
    plan = migrate.run(root, dry_run=a.dry_run)
    if not plan.changes:
        print("Nothing to migrate: this brain already uses the current names.")
        return 0
    print(("Would change" if a.dry_run else "Changed") + f" ({len(plan.changes)}):")
    for c in plan.changes:
        print(f"  - {c}")
    if not a.dry_run:
        print("Run brain check, review the diff, then commit.")
    return 0


# ---------------------------------------------------------------- parser

def build_parser() -> argparse.ArgumentParser:
    d = defaults()
    levels = "/".join(d["assistant"]["levels"])
    ap = argparse.ArgumentParser(prog="brain", description=f"Brain_Standard {d['brain']['version']}")
    ap.add_argument("--root", help="folder that holds brain.toml (default: search upwards from here)")
    ap.add_argument("--version", action="version", version=f"brain {d['brain']['version']}")
    ap.add_argument("--think", action="store_true", help="show each processing step on stderr as the brain works")
    sub = ap.add_subparsers(dest="command", required=True)

    p = sub.add_parser("capture", help="write your words to the Inbox")
    p.add_argument("text", nargs="+")
    p.add_argument("--channel", help=f"where it came from: hand, voice, telegram… (default: {d['capture']['default_channel']})")
    p.set_defaults(fn=cmd_capture)

    p = sub.add_parser("submit", help="submit a fact with its source record through G1")
    p.add_argument("file")
    p.set_defaults(fn=cmd_submit)

    p = sub.add_parser("check", help="check the vault against the rules and trust gates")
    p.set_defaults(fn=cmd_check)

    p = sub.add_parser("turn", help="close a turn")
    p.add_argument("type", help="/".join(d["turn"]["types"]))
    p.add_argument("summary", nargs="+")
    p.set_defaults(fn=cmd_turn)

    p = sub.add_parser("weekly", help="Weekly Review metrics")
    p.add_argument("--save", action="store_true", help="save to the weekly folder")
    p.set_defaults(fn=cmd_weekly)

    name = d["assistant"]["name"]
    p = sub.add_parser("assign", help=f"assign a next action to {name} (owner only)")
    p.add_argument("match", help="text found in exactly one open next action")
    p.add_argument("level", help=levels)
    p.set_defaults(fn=cmd_assign)

    p = sub.add_parser("assigned", help=f"list open tasks assigned to {name}")
    p.add_argument("--level", help=f"{levels}: only tasks at this level or below")
    p.set_defaults(fn=cmd_assigned)

    p = sub.add_parser("report", help=f"{name} reports an assigned task done; the result goes to the Inbox")
    p.add_argument("number", nargs="?", help="position in brain assigned, or the task's id (an id starting with - needs "
                   "'--' before it, or --id=<id>)")
    p.add_argument("result", nargs="+")
    p.add_argument("--id", help="the task's id, instead of the position; write --id=<id> when it starts with -")
    p.add_argument("--level", help=f"{levels}: the same --level used with brain assigned")
    p.set_defaults(fn=cmd_report)

    p = sub.add_parser("kg", help="the knowledge graph: read before a conversation, updated after it")
    kgs = p.add_subparsers(dest="sub", required=True)
    p.set_defaults(fn=cmd_kg)
    q = kgs.add_parser("build", help="bring the graph up to date (only changed notes are read again)")
    q.add_argument("--full", action="store_true"); q.add_argument("--llm", action="store_true"); q.add_argument("--no-llm", action="store_true")
    q = kgs.add_parser("ask", help="what the graph holds about a question"); q.add_argument("question", nargs="+")
    q.add_argument("--max", type=int); q.add_argument("--hops", type=int)
    kgs.add_parser("stats", help="size, trust and hubs of the graph")
    q = kgs.add_parser("suggest", help="gaps the graph sees"); q.add_argument("--max", type=int, default=15)
    q = kgs.add_parser("remember", help="fold a conversation turn into the graph (for agents without hooks)")
    q.add_argument("--prompt", help="the owner's message, verbatim"); q.add_argument("--summary"); q.add_argument("--session")
    q = kgs.add_parser("import", help="copy the skeleton of graphs kept outside the vault (nodes.jsonl/edges.jsonl)")
    q.add_argument("path", nargs="?", help="folder holding one folder per graph; default [kg] import_root")
    q.add_argument("--only", nargs="+", help="only these graph folders")
    q = kgs.add_parser("export", help="write the graph as JSON for ai-knowledge-graph's tools"); q.add_argument("path")
    q = kgs.add_parser("drive", help="map every folder and file under the platform root ([drive] root)")
    q.add_argument("--full", action="store_true", help="read every folder again, not only the ones that changed")
    q = kgs.add_parser("draw", help="write an HTML picture of the platform map and the knowledge graph")
    q.add_argument("path"); q.add_argument("--files", action="store_true", help="one node per file, not only folders")
    q.add_argument("--no-knowledge", action="store_true"); q.add_argument("--fragment", action="store_true")

    p = sub.add_parser("where", help="where something lives on the platform root: read the map before the disk")
    p.add_argument("query", nargs="+"); p.add_argument("--max", type=int); p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_where)

    p = sub.add_parser("search", help="find notes by keyword (BM25); with or without diacritics")
    p.add_argument("query", nargs="+"); p.add_argument("--max", type=int, help="results (default [search] k, 8)")
    p.add_argument("--json", action="store_true")
    p.add_argument("--agent", action="store_true", help="the short form an agent receives (best first and last)")
    p.set_defaults(fn=cmd_search)

    p = sub.add_parser("index", help="bring the search index up to date (only changed notes are read again)")
    p.add_argument("--rebuild", action="store_true", help="drop the index and read every note again")
    p.set_defaults(fn=cmd_index)

    p = sub.add_parser("eval", help="measure search on the owner's questions: recall@k and MRR")
    p.add_argument("--k", type=int); p.add_argument("--json", action="store_true")
    p.add_argument("--compare", action="store_true", help="the same questions with and without recency and links")
    p.set_defaults(fn=cmd_eval)

    p = sub.add_parser("read", help="read a note by its vault path, with numbered lines (never outside the vault)")
    p.add_argument("path"); p.add_argument("--from", dest="start", type=int, default=1)
    p.add_argument("--lines", type=int, help="at most this many lines (default and cap: [read] max_lines)")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_read)

    p = sub.add_parser("cite-check", help="check every path:line citation in a text: the note, the line, the quote")
    p.add_argument("file", nargs="?", help="a file with the text, or - for stdin (the default)")
    p.add_argument("--text", help="the text itself"); p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_cite_check)

    p = sub.add_parser("dashboard", help="a read-only page on 127.0.0.1 that shows how the brain is running")
    p.add_argument("--port", type=int, help=f"default [dashboard] port, {d['dashboard']['port']}")
    p.add_argument("--host", default="127.0.0.1", help="listen address; anything but 127.0.0.1 prints a warning")
    p.add_argument("--open", action="store_true", help="open the page in the default browser")
    p.add_argument("--json", action="store_true", help="print the data once (schema 1) and exit")
    p.set_defaults(fn=cmd_dashboard)

    p = sub.add_parser("script", help="the script library: every AI-generated script, by topic, one file per OS")
    scs = p.add_subparsers(dest="sub", required=True)
    p.set_defaults(fn=cmd_script)
    oses = "/".join([*d["scripts"]["os"].keys(), d["scripts"]["any_os"]])
    for verb, helptext in (("add", "file a script into the library (copy it, write its manifest, record its hash)"),
                           ("save", "the same, with the script on stdin (for agents)")):
        q = scs.add_parser(verb, help=helptext)
        if verb == "add":
            q.add_argument("file", help="the script, or - for stdin")
        q.add_argument("--name", help="short name, e.g. check-port (default: from the file name)")
        q.add_argument("--os", help=f"{oses} (default: from the extension and the commands used)")
        q.add_argument("--topic", help="52.02, 02 or network (default: chosen by keywords)")
        q.add_argument("--purpose", help="one line: what it does (default: its leading comment)")
        q.add_argument("--prompt", help="the owner's request that produced it, verbatim")
        q.add_argument("--by", help="who generated it: claude-code, chatgpt, owner… (default: agent or owner)")
        q.add_argument("--ext", help="with stdin: the extension, e.g. sh or ps1")
        q.add_argument("--filename", help="with stdin: the original file name")
        q.add_argument("--replace", action="store_true", help="save over a variant that has other content")
        q.add_argument("--origin", help="where the script was first written (default: the file given; - for none)")
        q.add_argument("--json", action="store_true")
    q = scs.add_parser("list", help="scripts with their OS coverage")
    q.add_argument("query", nargs="*"); q.add_argument("--topic"); q.add_argument("--os"); q.add_argument("--json", action="store_true")
    scs.add_parser("topics", help="topics, their AC.ID and keywords")
    q = scs.add_parser("sync", help="record files changed by hand and refresh every manifest")
    q.add_argument("--by")
    q = scs.add_parser("move", help="move a script to another topic"); q.add_argument("name"); q.add_argument("topic")
    q = scs.add_parser("graph", help="the code graph of the library: topic, OS, commands called, imports")
    q.add_argument("--json", action="store_true")

    p = sub.add_parser("hook", help="turn hooks for agent platforms (Claude Code): read the graph, remember the turn")
    p.add_argument("event", choices=["prompt", "stop", "script"])
    p.set_defaults(fn=cmd_hook)

    p = sub.add_parser("thinking", help="replay how recent flows were processed, step by step (the thinking log)")
    p.add_argument("--last", type=int, help=f"how many flows (default [thinking] replay_runs, {d['thinking']['replay_runs']})")
    p.add_argument("--flow", help="only this flow, e.g. capture, submit, search, kg ask")
    p.add_argument("--follow", action="store_true", help="keep printing new flows as they finish (Ctrl+C to stop)")
    p.add_argument("--gate", help="only flows that went through this trust gate, and only their steps there: G1–G4")
    p.add_argument("--lane", help="only flows that wrote to or read this lane, and only those steps: "
                   "inbox, action, knowledge, files")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_thinking)

    p = sub.add_parser("migrate", help="convert a 3.0 or 4.0 brain to the current names")
    p.add_argument("--dry-run", action="store_true", help="show what would change, change nothing")
    p.set_defaults(fn=cmd_migrate)
    for p in list(sub.choices.values()) + list(kgs.choices.values()):   # --think also after the command name
        p.add_argument("--think", action="store_true", dest="think_here", default=False, help=argparse.SUPPRESS)
    return ap


NO_FLOW = ("dashboard", "thinking")   # long-running or reading the log itself: not a data flow


def flow_name(a) -> str:
    return f"{a.command} {a.sub}" if getattr(a, "sub", None) else a.command


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    a = build_parser().parse_args(argv)
    flag = a.think or getattr(a, "think_here", False)
    actor = "agent" if os.environ.get("BRAIN_ACTOR", "").lower() == "agent" else "owner"
    try:
        if a.fn is cmd_migrate:
            root = Path(a.root).resolve() if a.root else find_root()
            if root is None:
                raise BrainError("No brain.toml found. Run inside a brain folder or pass --root.", code=1)
            cfg = merge(defaults(), {})
            with thinking.flow(root, cfg, "migrate", thinking.mode(cfg, flag), actor):
                step("Read the brain", f"{root.name}: look for 3.0 and 4.0 names")
                return cmd_migrate(root, a)
        brain = open_brain(a.root)
        if a.command in NO_FLOW:
            return a.fn(brain, a)
        with thinking.flow(brain.root, brain.cfg, flow_name(a), thinking.mode(brain.cfg, flag), actor):
            return a.fn(brain, a)
    except BrainError as e:
        print(str(e), file=sys.stderr)
        return e.code
