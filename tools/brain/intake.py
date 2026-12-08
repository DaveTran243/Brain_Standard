"""Getting things in: your words go straight to the Inbox; facts from an agent go through G1."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from . import gates, notes, thinking
from .config import Brain, BrainError


def capture(brain: Brain, text: str, channel: str | None = None) -> str:
    text = " ".join(text.split())
    thinking.step("Read the words", f"{len(text.split())} words, spaces collapsed; the words are kept verbatim")
    if not text:
        raise BrainError("Nothing to capture.")
    given = channel
    channel = channel or brain.cfg["capture"]["default_channel"]
    thinking.step("Note where it came from", f"channel {thinking.clean(channel, 20)}"
                  + ("" if given else " (the default, no --channel given)"))
    thinking.step("Choose the gate", "the owner's own words skip G1: only facts an agent brings in need a source record",
                  "info")
    thinking.step("Hold the two questions", "not now: everything goes to the one Inbox first, the owner clarifies later",
                  "info", lane="inbox")
    notes.append(brain.path("inbox"), f"- [{brain.stamp}] ({channel}) {text}\n", brain.cfg["files"]["inbox_header"])
    thinking.step("Write to the Inbox", f"one dated line appended to {brain.rel(brain.path('inbox'))}", lane="inbox")
    thinking.outcome("captured to the Inbox")
    return text


@dataclass
class Submission:
    outcome: str        # card, literature, fleeting, reject
    title: str
    grade: str
    saved_as: Path | None = None
    warning: str = ""


def submit(brain: Brain, file: Path) -> Submission:
    """Run G1 on a file with a source record. Raises BrainError when the record is returned."""
    thinking.step("Open the submitted item", thinking.clean(file.name, 60))
    if not file.is_file():
        raise BrainError(f"File not found: {file}")
    g = brain.gates
    text = notes.read(file)
    fm, body = notes.frontmatter(text)
    thinking.step("Read the source record", f"{len(fm)} front matter fields", gate="G1")
    warning = ""
    if missing := gates.missing_fields(fm, g):
        warning = f"G1 returned {file.name}: missing {', '.join(missing)}."
        thinking.step("G1 · check the required fields", f"missing {', '.join(missing)}"
                      + ("; strict gates return the item" if g["strict"] else "; not strict, so it goes on with a warning"),
                      "fail" if g["strict"] else "warn", gate="G1")
        if g["strict"]:
            raise BrainError(warning + " Complete the source record and submit again.")
    else:
        thinking.step("G1 · check the required fields", f"all {len(g['required_fields'])} present: "
                      + ", ".join(g["required_fields"]), gate="G1")
    grade = fm.get("grade", "").strip().upper()
    outcome = gates.reach(grade, g)
    thinking.step("G1 · read the Admiralty grade", f"grade {thinking.clean(grade, 8) or 'none'}: "
                  + gates.explain(grade, g), "fail" if outcome in (gates.MALFORMED, gates.REJECT) else "ok", gate="G1")
    if outcome == gates.MALFORMED:
        raise BrainError(f"G1 returned {file.name}: grade '{grade}' must be {gates.grade_format(g)}.")
    title = notes.title(body, file.stem)
    if outcome == gates.REJECT:
        notes.append(brain.path("rejected_log"),
                     f"- [{brain.stamp}] rejected · {grade} · {file.name} · {fm.get('source', '')}\n",
                     brain.cfg["files"]["rejected_log_header"])
        thinking.step("Log the rejection", f"one line in {brain.rel(brain.path('rejected_log'))}; nothing enters the Inbox",
                      "warn", gate="G1")
        thinking.outcome(f"G1 rejected · grade {grade}", "warn")
        return Submission(outcome, title, grade, warning=warning)
    added = {"max_reach": outcome, "submitted": f"{brain.today:%Y-%m-%d}"}
    reach_name = g["reach_names"][outcome]
    for gate, ok, why in gates.later(grade, g):
        thinking.step(f"{gate} · {gates.GATE_NAMES[gate]}", why, "ok" if ok else "info", gate=gate, lane="knowledge")
    thinking.step("Decide how far it may go", f"max_reach {outcome} ({reach_name})", gate="G1", lane="knowledge")
    if outcome == gates.FLEETING:
        added["label"] = g["unverified_label"]
        thinking.step("Label it", f"{g['unverified_label']}: a lead to check, not a fact", "warn", lane="knowledge")
    name = f"{brain.now:%Y%m%d-%H%M%S}-{notes.slug(file.stem)}.md"
    target = brain.path("inbox_agent") / name
    notes.write(target, notes.add_frontmatter(text, added))
    thinking.step("Save the item", f"{brain.rel(target)}, with max_reach and submitted added", lane="inbox")
    agent_dir = brain.cfg["paths"]["inbox_agent"].rsplit("/", 1)[-1]
    notes.append(brain.path("inbox"),
                 f"- [{brain.stamp}] (agent) {title} · {grade} · up to {reach_name} → {agent_dir}/{name}\n",
                 brain.cfg["files"]["inbox_header"])
    thinking.step("Point the Inbox at it", f"one line in {brain.rel(brain.path('inbox'))}; the owner clarifies it later",
                  lane="inbox")
    thinking.outcome(f"G1 passed · grade {grade} · up to {reach_name}", "warn" if warning else "ok")
    return Submission(outcome, title, grade, target, warning)
