"""brain check: every rule, with its code. Returns (errors, warnings)."""
from __future__ import annotations

import os
import re
import unicodedata
from pathlib import Path

from . import assistant, drive, gates, notes
from .config import CONFIG_FILE, Brain, defaults

VERSION_RE = re.compile(r"\d+\.\d+\.\d+")
ABSOLUTE_RE = re.compile(r"^(?:[A-Za-z]:|[/\\~])")
JD_FOLDER_RE = re.compile(r"^(\d\d)\.\d\d\b")


DROPPED_CATEGORIES = {"Cc", "Cf", "Zl", "Zp"}   # control, format (bidi marks…) and line or paragraph separators


def shown(brain: Brain, value) -> str:
    """A value taken from a note, as a finding may repeat it: control characters dropped, cut to
    [checks] max_value_chars with an ellipsis (TM-02). A note cannot smuggle a line break, a terminal escape or a long
    instruction into the text an agent or a console reads."""
    text = "".join(c for c in str(value) if unicodedata.category(c) not in DROPPED_CATEGORIES)
    limit = brain.cfg["checks"]["max_value_chars"]
    return text if len(text) <= limit else text[:limit] + "…"


def rule_on(brain: Brain, key: str) -> bool:
    """One rule switch of [checks]. The rules and hints() read a switch the same way, so the note never disagrees
    with what brain check actually runs."""
    return bool(brain.cfg["checks"].get(key, True))


def _notes(brain: Brain, key: str):
    for p in notes.list_notes(brain.path(key), brain.cfg["files"]["template_prefix"]):
        fm, body = notes.frontmatter(notes.read(p))
        yield p, fm, body


# Which trust gate and which lane each rule family belongs to (the thinking steps of brain check, docs/thinking.md).
RULE_GATE = {"G1": "G1", "G2": "G2", "G3": "G3", "G4": "G4"}
RULE_LANE = {"G1": "inbox", "G2": "knowledge", "G3": "knowledge", "G4": "knowledge", "KN": "knowledge",
             "VD": "knowledge", "KG": "knowledge", "AC": "action", "EX": "action", "AS": "action", "JD": "files"}


def family(finding: str) -> str:
    """The family of a finding: 'G1' for 'G1-02 · …', 'other' when it has no code."""
    return finding.split(" · ", 1)[0].split("-", 1)[0] if " · " in finding else "other"


def coverage(brain: Brain) -> dict[str, str]:
    """What each gate and lane holds that brain check looks at, as a short phrase per G1–G4 and per lane."""
    prefix, g = brain.cfg["files"]["template_prefix"], brain.gates

    def fms(key):
        return [notes.frontmatter(notes.read(p))[0] for p in notes.list_notes(brain.path(key), prefix)]

    agent, lit, perm, flt, proj = (fms(k) for k in ("inbox_agent", "literature", "permanent", "fleeting", "projects"))
    graded_lit = sum(1 for fm in lit if fm.get("grade"))
    graded_perm = sum(1 for fm in perm if fm.get("grade"))
    cards = 0
    if rule_on(brain, "g4_cards"):
        for key in brain.cfg["checks"]["card_lanes"]:
            cards += sum(1 for fm in fms(key) if str(fm.get("cards", "")).isdigit() and int(fm["cards"]) > 0)
    na = brain.path("next_actions")
    open_na = len(re.findall(r"^\s*- \[ \]", notes.read(na), flags=re.M)) if na.is_file() else 0
    inbox = len(notes.dated_lines(brain.path("inbox")))
    jd = len(drive.jd_entries(brain)) if rule_on(brain, "jd_index") else None
    return {
        "G1": f"{len(agent)} agent item(s) in the Inbox: full source record, a grade that is not rejected",
        "G2": f"{graded_lit} graded literature note(s): source {gates.span(g['literature_sources'])}, an archived copy",
        "G3": f"{graded_perm} graded permanent note(s): credibility {gates.span(g['permanent_credibility'])}",
        "G4": (f"{cards} note(s) with cards: credibility {gates.span(g['card_credibility'])}, not past valid_until"
               if rule_on(brain, "g4_cards") else "switched off in [checks] g4_cards"),
        "inbox": f"{inbox} dated line(s), {len(agent)} agent item(s)",
        "action": f"{len(proj)} project(s), {open_na} open next action(s), assignments",
        "knowledge": f"{len(flt)} fleeting, {len(lit)} literature, {len(perm)} permanent note(s), the knowledge graph",
        "files": (f"{jd} Johnny Decimal index line(s) against the folders" if jd is not None
                  else "switched off in [checks] jd_index"),
    }


def check(brain: Brain) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    g = brain.gates
    today = brain.today
    rel = brain.rel

    def v(value) -> str:
        return shown(brain, value)

    # G1 · agent items already in the Inbox
    for p, fm, _ in _notes(brain, "inbox_agent"):
        if missing := gates.missing_fields(fm, g):
            errors.append(f"G1-01 · {rel(p)}: agent item is missing {', '.join(missing)}")
            continue
        r = gates.reach(fm.get("grade", ""), g)
        if r == gates.MALFORMED:
            errors.append(f"G1-02 · {rel(p)}: grade '{v(fm.get('grade'))}' is malformed")
        elif r == gates.REJECT:
            errors.append(f"G1-03 · {rel(p)}: grade {v(fm.get('grade'))} should have been rejected but is in the Inbox")

    # G2 · literature with a grade
    for p, fm, _ in _notes(brain, "literature"):
        grade = fm.get("grade", "").upper()
        if not grade:
            continue
        parsed = gates.parse_grade(grade, g)
        if parsed is None:
            errors.append(f"G2-01 · {rel(p)}: grade '{v(grade)}' is malformed")
        elif parsed[0] not in g["literature_sources"]:
            errors.append(f"G2-02 · {rel(p)}: literature needs source {gates.span(g['literature_sources'])}, has {v(grade)}")
        if not fm.get("archived"):
            errors.append(f"G2-03 · {rel(p)}: no archived copy (archived)")

    # G3 and permanent-note rules
    link_keys = brain.cfg["notes"]["link_keys"]
    for p, fm, body in _notes(brain, "permanent"):
        if not notes.LINK_RE.search(body) and not any(notes.LINK_RE.search(fm.get(k, "")) for k in link_keys):
            errors.append(f"KN-01 · {rel(p)}: permanent note links to no other note")
        grade = fm.get("grade", "").upper()
        if grade:
            parsed = gates.parse_grade(grade, g)
            if parsed is None:
                errors.append(f"G3-01 · {rel(p)}: grade '{v(grade)}' is malformed")
            elif parsed[1] not in g["permanent_credibility"]:
                errors.append(f"G3-02 · {rel(p)}: permanent needs credibility {gates.span(g['permanent_credibility'])}, has {v(grade)}")
        if not fm.get("id"):
            warnings.append(f"KN-02 · {rel(p)}: permanent note has no id")

    # KN-03 · old fleeting notes
    max_days = brain.cfg["clarify"]["fleeting_max_days"]
    date_keys = brain.cfg["notes"]["date_keys"]
    for p, fm, _ in _notes(brain, "fleeting"):
        age = (today - notes.note_date(p, fm, date_keys)).days
        if age > max_days:
            warnings.append(f"KN-03 · {rel(p)}: fleeting note is {age} days old; move it to literature or delete it")

    # VD-01 · past valid_until
    for key in ("literature", "permanent", "inbox_agent"):
        for p, fm, _ in _notes(brain, key):
            end = notes.expires_on(fm.get("valid_until", ""))
            if end and today >= end:
                warnings.append(f"VD-01 · {rel(p)}: past its valid_until date ({v(fm.get('valid_until'))})")

    # AC and EX · projects (no limit on the number of projects or next actions)
    na = brain.path("next_actions")
    next_actions = notes.read(na) if na.is_file() else ""
    pc, ex = brain.cfg["project"], brain.cfg["execution"]
    for p, fm, _ in _notes(brain, "projects"):
        status = fm.get("status", "")
        if status not in pc["statuses"]:
            errors.append(f"AC-01 · {rel(p)}: status must be one of {', '.join(pc['statuses'])}")
            continue
        if status == pc["active_status"]:
            for k in pc["required_when_active"]:
                if not fm.get(k):
                    errors.append(f"AC-02 · {rel(p)}: missing {k}; set it when the project is created")
            has_board = bool(fm.get("board"))
            if ex["warn_milestone_without_board"] and fm.get("milestone") and not has_board:
                warnings.append(f"EX-01 · {rel(p)}: has a milestone but no board")
            if ex["warn_project_without_task"] and not has_board and f"[[{p.stem}]]" not in next_actions:
                warnings.append(f"EX-02 · {rel(p)}: active project has no task in Next Actions or on a board")
            end = notes.expires_on(fm.get("due", ""))
            if end and today >= end:
                warnings.append(f"EX-03 · {rel(p)}: past its due date {v(fm.get('due'))}")
        if status == pc["stopped_status"] and not fm.get("stop_reason"):
            warnings.append(f"AC-03 · {rel(p)}: stopped project should record a stop_reason")

    # AS · assignments
    levels = brain.assistant["levels"]
    for a in assistant.assignments(brain):
        if a.done:
            continue
        if not a.level:
            errors.append(f"AS-01 · next action line {a.line + 1}: {brain.assistant['label']} needs a level "
                          f"({', '.join(levels)})")
        elif assistant.is_stale(brain, a):
            warnings.append(f"AS-02 · next action line {a.line + 1}: assigned {(today - a.assigned).days} days ago "
                            "and still open")
    # SC · the script library (ADR-21)
    from . import scripts
    sc_errors, sc_warnings = scripts.check(brain)
    errors += sc_errors
    warnings += sc_warnings

    # KG-01 · the knowledge graph is missing or lags the vault (hooks keep it current; hand edits do not)
    if brain.cfg["kg"]["enabled"]:
        from . import kg
        behind = kg.stale(brain)
        if not brain.path("kg_triples").is_file() and behind:
            warnings.append("KG-01 · no knowledge graph yet: brain kg build")
        elif behind > brain.cfg["kg"]["max_stale_documents"]:
            warnings.append(f"KG-01 · {behind} documents changed since the knowledge graph was built: brain kg build")
    warnings += _new_rules(brain)
    return errors, warnings


# ---------------------------------------------------------------- rules added in 4.6.0 (ADR-22): warnings only

def _lanes(brain: Brain, keys: list[str], cache: dict) -> list[tuple[Path, str, dict, str]]:
    """(path, text, frontmatter, body) of the notes in the given [paths] lanes; each lane is read once per check()."""
    out = []
    for key in keys:
        if key not in cache:
            rows = []
            for p in notes.list_notes(brain.path(key), brain.cfg["files"]["template_prefix"]):
                text = notes.read(p)
                fm, body = notes.frontmatter(text)
                rows.append((p, text, fm, body))
            cache[key] = rows
        out += cache[key]
    return out


def _new_rules(brain: Brain) -> list[str]:
    """The findings of the rules added in 4.6.0, in a fixed order, so they always come after the older ones."""
    cfg, today, rel = brain.cfg["checks"], brain.today, brain.rel

    def v(value) -> str:
        return shown(brain, value)

    cache: dict = {}
    out: list[str] = []

    if rule_on(brain, "unclosed_frontmatter"):                                   # FM-01
        for p, text, _, _ in _lanes(brain, cfg["frontmatter_lanes"], cache):
            if notes.has_unclosed_frontmatter(text):
                out.append(f"FM-01 · {rel(p)}: frontmatter opens with --- but never closes; its keys are not read")

    if rule_on(brain, "unreadable_dates"):                                       # VD-02, EX-04
        for p, _, fm, _ in _lanes(brain, cfg["valid_until_lanes"], cache):
            if notes.unreadable_date(fm.get("valid_until", "")):
                out.append(f"VD-02 · {rel(p)}: valid_until '{v(fm.get('valid_until'))}' is not a date "
                           "(YYYY-MM-DD or YYYY-MM)")
        pc = brain.cfg["project"]
        for p, _, fm, _ in _lanes(brain, ["projects"], cache):
            if fm.get("status") == pc["active_status"] and notes.unreadable_date(fm.get("due", "")):
                out.append(f"EX-04 · {rel(p)}: due '{v(fm.get('due'))}' is not a date (YYYY-MM-DD or YYYY-MM)")

    if rule_on(brain, "g4_cards"):                                               # G4-01, G4-02
        g = brain.gates
        for p, _, fm, _ in _lanes(brain, cfg["card_lanes"], cache):
            cards = fm.get("cards", "")
            parsed = gates.parse_grade(fm.get("grade", ""), g)
            if not cards.isdigit() or int(cards) <= 0 or parsed is None:
                continue
            if parsed[1] not in g["card_credibility"]:
                out.append(f"G4-01 · {rel(p)}: has {int(cards)} cards but grade {v(fm['grade'].upper())}; cards need "
                           f"credibility {gates.span(g['card_credibility'])}")
            end = notes.expires_on(fm.get("valid_until", ""))
            if end and today >= end:
                out.append(f"G4-02 · {rel(p)}: has {int(cards)} cards but is past its valid_until date "
                           f"({v(fm.get('valid_until'))})")

    if rule_on(brain, "jd_index"):                                               # JD-01, JD-02
        out += _jd_findings(brain)

    if rule_on(brain, "task_ids"):                                               # AS-03
        first: dict[str, int] = {}
        for line, tid in assistant.task_ids(brain):
            if tid.isdigit():
                out.append(f"AS-03 · next action line {line + 1}: id {tid} has only digits; an id starts with a letter")
            elif tid in first:
                out.append(f"AS-03 · next action line {line + 1}: id {tid} is also on line {first[tid] + 1}")
            else:
                first[tid] = line

    if rule_on(brain, "version_drift"):                                          # VR-01
        drift = _version_drift(brain)
        if drift and drift[0] == "major":
            _, have, cli = drift
            out.append(f"VR-01 · {CONFIG_FILE}: this brain records version {have}, the CLI is {cli}; once the brain "
                       f'works with this CLI, set version = "{cli}" under [brain] in {CONFIG_FILE}')
    return out


def _jd_findings(brain: Brain) -> list[str]:
    """JD-01 (an index line whose folder is missing) and JD-02 (a numbered folder with no index line). The index is read
    with drive.jd_entries(), which skips the example under "Line format". Nothing here opens a file other than the index,
    and a location outside the vault is never looked at (ADR-23)."""
    index = brain.cfg["drive"].get("jd_index") or ""
    if not index or not (brain.vault / index).is_file():
        return []
    entries = drive.jd_entries(brain)
    mark = brain.cfg["johnny_decimal"]["closed_mark"]
    out = []
    vault = brain.vault.resolve()
    for e in entries:
        loc = e["fields"].get("location", "")
        if not loc or (mark and mark in e["line"]) or ABSOLUTE_RE.match(loc):
            continue
        if _through_link(brain.vault, loc):            # a link is not judged: a loop or a link out reads as missing on Windows
            continue
        try:
            target = (brain.vault / loc).resolve()
        except (RuntimeError, OSError, ValueError):   # a link loop (RuntimeError before Python 3.13), an odd path: skip it
            continue
        if vault not in target.parents and target != vault:
            continue
        if _is_missing(target):
            out.append(f"JD-01 · {index}: {e['id']} {shown(brain, e['name'])} points to {shown(brain, loc)}, which does not exist")
    lo, hi = _area(brain)
    have = {e["id"] for e in entries}
    code, prefix = brain.path("code"), brain.cfg["files"]["template_prefix"]
    for d1 in _subdirs(code, prefix):
        for d in [d1, *_subdirs(d1, prefix)]:
            m = JD_FOLDER_RE.match(d.name)
            if m and lo <= int(m.group(1)) <= hi and d.name[:5] not in have:
                out.append(f"JD-02 · {brain.rel(d.parent)}/{shown(brain, d.name)}: folder has no line in {index}")
    return out


def _through_link(vault: Path, loc: str) -> bool:
    """True when a part of vault/loc that is there is a symbolic link. JD-01 does not follow links, as JD-02 does not:
    Windows reports a link loop as a missing file, so a link cannot be told apart from a folder that is gone."""
    path = vault
    for part in Path(loc).parts:
        path = path / part
        try:
            if os.path.islink(path):
                return True
            if not os.path.lexists(path):
                return False
        except (OSError, ValueError):
            return True
    return False


def _is_missing(target: Path) -> bool:
    """True when nothing is at target. False when something is, and also when it cannot be told (a link loop, no right to
    look): a finding is made only for a folder that is plainly not there."""
    try:
        os.stat(target)
    except (FileNotFoundError, NotADirectoryError):
        return True
    except (OSError, ValueError):
        return False
    return False


def _subdirs(folder: Path, prefix: str) -> list[Path]:
    if not folder.is_dir():
        return []
    with os.scandir(folder) as it:
        return sorted((Path(e.path) for e in it if e.is_dir(follow_symlinks=False) and not e.name.startswith(prefix)),
                      key=lambda p: p.name)


def _area(brain: Brain) -> tuple[int, int]:
    m = re.fullmatch(r"\s*(\d+)\s*-\s*(\d+)\s*", str(brain.cfg["johnny_decimal"]["area"]))
    return (int(m.group(1)), int(m.group(2))) if m else (50, 59)


def _version_drift(brain: Brain) -> tuple[str, str, str] | None:
    """("major" | "minor", brain's version, CLI's version) when the first or second number differs; None when the third
    differs, a version is missing or not x.y.z. The merged configuration gives a brain that records no version the CLI's."""
    have, cli = brain.cfg["brain"].get("version"), defaults()["brain"]["version"]
    if not (isinstance(have, str) and VERSION_RE.fullmatch(have) and VERSION_RE.fullmatch(cli)):
        return None
    a, b = have.split("."), cli.split(".")
    if a[0] != b[0]:
        return "major", have, cli
    if a[1] != b[1]:
        return "minor", have, cli
    return None


def hints(brain: Brain) -> list[str]:
    """Gentle reminders, neither errors nor warnings. brain check prints each as 'Note: <hint>' after its result;
    nothing else reads them, so the exit code, the warning count and brain turn never change."""
    out = []
    if rule_on(brain, "version_drift"):                                          # VR-02
        drift = _version_drift(brain)
        if drift and drift[0] == "minor":
            _, have, cli = drift
            out.append(f'VR-02 · {CONFIG_FILE}: this brain records version {have}, the CLI is {cli}; '
                       f'set version = "{cli}" under [brain] in {CONFIG_FILE}')
    # CK-01 lists what is turned off or silenced: a switch that is false, a list of lanes emptied so its rule reads no
    # note, and an emptied [drive] jd_index so JD-01 and JD-02 find no index (TM-01). It has no switch of its own.
    base = defaults()
    off = [k for k, v in base["checks"].items() if isinstance(v, bool) and not rule_on(brain, k)]
    off += [f"{k} = []" for k, v in base["checks"].items()
            if isinstance(v, list) and v and brain.cfg["checks"].get(k) == []]
    if base["drive"].get("jd_index") and brain.cfg["drive"].get("jd_index") == "":
        off.append('[drive] jd_index = ""')
    if off:
        out.append(f"CK-01 · {CONFIG_FILE}: rules turned off in [checks]: {', '.join(off)}; brain check does not run them")
    return out
