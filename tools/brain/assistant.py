"""The assistant loop: you assign next actions, the assistant follows up and reports back to the Inbox."""
from __future__ import annotations

import datetime as dt
import hashlib
import re
from dataclasses import dataclass

from . import notes, thinking
from .config import Brain, BrainError

TASK_RE = re.compile(r"^(\s*)- \[([ xX])\] (.*)$")
ASSIGNED_RE = re.compile(r"· assigned (\d{4}-\d{2}-\d{2})")
DONE_RE = re.compile(r"· done (\d{4}-\d{2}-\d{2})")


VALID_ID_RE = re.compile(r"-?[A-Za-z][A-Za-z0-9-]*")   # an id the CLI makes starts with a letter; a hand-written one may start with "-"


def id_re(brain: Brain) -> re.Pattern:
    """The ` · id:<id>` segment of a task line; the key comes from [assistant] id_key (ADR-25)."""
    return re.compile(r"· " + re.escape(brain.assistant["id_key"]) + r":([^\s·]+)")


def task_ids(brain: Brain) -> list[tuple[int, str]]:
    """(line index, id text) of every next action that carries an id segment, open or done, assigned or not."""
    p = brain.path("next_actions")
    if not p.is_file():
        return []
    rx = id_re(brain)
    out = []
    for i, line in enumerate(notes.read(p).splitlines()):
        m = TASK_RE.match(line)
        if m and (im := rx.search(m.group(3))):
            out.append((i, im.group(1)))
    return out


def new_id(brain: Brain, text: str, taken: set[str]) -> str:
    """id_prefix plus id_length hex characters of sha1(stamp|text|n); n grows until the id is not taken."""
    prefix, length = brain.assistant["id_prefix"], brain.assistant["id_length"]
    if not prefix[:1].isalpha():
        raise BrainError("[assistant] id_prefix must start with a letter.")
    n = 0
    while True:
        cand = prefix + hashlib.sha1(f"{brain.stamp}|{text}|{n}".encode("utf-8")).hexdigest()[:length]
        if cand not in taken:
            return cand
        n += 1


@dataclass
class Assignment:
    """A next action carrying the assignment label."""

    line: int                  # line index in the Next Actions file
    done: bool
    level: str                 # "" when the level is missing or unknown
    text: str
    assigned: dt.date | None
    done_on: dt.date | None
    id: str = ""               # "" when the line has no id; ids are added by brain assign


def label_re(brain: Brain) -> re.Pattern:
    return re.compile(re.escape(brain.assistant["label"]) + r"(?::([\w-]+))?(?![\w:-])")


def assignments(brain: Brain) -> list[Assignment]:
    p = brain.path("next_actions")
    if not p.is_file():
        return []
    label, levels, rx = label_re(brain), brain.assistant["levels"], id_re(brain)
    out = []
    for i, line in enumerate(notes.read(p).splitlines()):
        m = TASK_RE.match(line)
        if not m or not (lm := label.search(m.group(3))):
            continue
        a, d = ASSIGNED_RE.search(line), DONE_RE.search(line)
        level = lm.group(1) or ""
        im = rx.search(m.group(3))
        out.append(Assignment(
            line=i, done=m.group(2) != " ", level=level if level in levels else "", text=m.group(3),
            assigned=dt.date.fromisoformat(a.group(1)) if a else None,
            done_on=dt.date.fromisoformat(d.group(1)) if d else None,
            id=im.group(1) if im and VALID_ID_RE.fullmatch(im.group(1)) else "",
        ))
    return out


def open_up_to(brain: Brain, max_level: str | None) -> list[Assignment]:
    """Open assignments with a valid level no higher than max_level (all levels when None)."""
    levels = brain.assistant["levels"]
    ceiling = levels.index(max_level) if max_level else len(levels) - 1
    return [a for a in assignments(brain) if not a.done and a.level and levels.index(a.level) <= ceiling]


def is_stale(brain: Brain, a: Assignment) -> bool:
    return bool(a.assigned) and (brain.today - a.assigned).days > brain.assistant["stale_after_days"]


def plain_text(brain: Brain, text: str) -> str:
    """Task text without the label and dates, for result lines."""
    text = ASSIGNED_RE.sub("", DONE_RE.sub("", id_re(brain).sub("", label_re(brain).sub("", text))))
    return " ".join(text.replace("· ·", "·").split()).strip(" ·")


def assign(brain: Brain, match: str, level: str) -> str:
    """Add the label and today's date to the one open next action containing match. Returns the task text."""
    levels = brain.assistant["levels"]
    if level not in levels:
        thinking.step("Check the level", f"'{thinking.clean(level, 12)}' is not one of {', '.join(levels)}", "fail")
        raise BrainError(f"Level must be one of: {', '.join(levels)}.")
    thinking.step("Check the level", f"{level}: the ceiling the assistant may work at on this task "
                  f"({levels.index(level) + 1} of {len(levels)})")
    p = brain.path("next_actions")
    match = " ".join(match.split())
    lines = notes.read(p).splitlines() if p.is_file() else []
    hits = [i for i, line in enumerate(lines)
            if (m := TASK_RE.match(line)) and m.group(2) == " " and match.lower() in m.group(3).lower()]
    thinking.step("Find the next action", f"{len(hits)} open next action(s) match in {brain.rel(p)}; exactly 1 is needed",
                  "ok" if len(hits) == 1 else "fail", lane="action")
    if len(hits) != 1:
        raise BrainError(f"Need exactly 1 open next action containing '{match}', found {len(hits)}.")
    i = hits[0]
    if label_re(brain).search(lines[i]):
        thinking.step("Check it is not assigned yet", f"line {i + 1} already carries {brain.assistant['label']}", "fail")
        raise BrainError(f"This task is already assigned to {brain.assistant['name']}. "
                         "Change its level by editing Next Actions if needed.")
    thinking.step("Check it is not assigned yet", f"line {i + 1} has no {brain.assistant['label']} label")
    task_id = ""
    if not id_re(brain).search(lines[i]):
        taken = {t for _, t in task_ids(brain)}
        task_id = f" · {brain.assistant['id_key']}:{new_id(brain, lines[i].strip(), taken)}"
        thinking.step("Give it an id", f"{task_id.strip(' ·')}, unique among {len(taken)} id(s) in Next Actions",
                      lane="action")
    else:
        thinking.step("Give it an id", "it already has one; kept", "info")
    lines[i] = f"{lines[i].rstrip()} · {brain.assistant['label']}:{level} · assigned {brain.today:%Y-%m-%d}{task_id}"
    notes.write(p, "\n".join(lines) + "\n")
    thinking.step("Label and date it", f"{brain.assistant['label']}:{level} · assigned {brain.today:%Y-%m-%d} on line {i + 1}",
                  lane="action")
    thinking.outcome(f"assigned at level {level}")
    return TASK_RE.match(lines[i]).group(3)


def _open_lines_with_id(brain: Brain, ref: str) -> list[int]:
    """Indexes of the open next actions that carry this id, at any level and whether or not they are assigned."""
    p = brain.path("next_actions")
    if not p.is_file():
        return []
    rx = id_re(brain)
    out = []
    for i, line in enumerate(notes.read(p).splitlines()):
        m = TASK_RE.match(line)
        if m and m.group(2) == " " and (im := rx.search(m.group(3))) and im.group(1) == ref:
            out.append(i)
    return out


def report(brain: Brain, ref: int | str, result: str, max_level: str | None) -> str:
    """Mark one open assignment done and write the result to the Inbox. ref is its position in brain assigned (digits)
    or its id. Returns the task text."""
    result = " ".join(result.split())
    thinking.step("Read the result", f"{len(result.split())} words")
    if not result:
        raise BrainError("A result sentence is required: what was done and where the result is.")
    open_ = open_up_to(brain, max_level)
    thinking.step("List the open assignments", f"{len(open_)} open at level {max_level or 'any'} or below", lane="action")
    ref = str(ref).strip()
    if ref.isdigit():
        number = int(ref)
        thinking.step("Find the task by position", f"number {number} of {len(open_)}",
                      "ok" if 1 <= number <= len(open_) else "fail")
        if not 1 <= number <= len(open_):
            raise BrainError(f"No task number {number}. Run brain assigned to see the list.")
        a = open_[number - 1]
    else:
        thinking.step("Find the task by id", f"id {thinking.clean(ref, 20)}; two open tasks with one id are never guessed")
        lines_with_id = _open_lines_with_id(brain, ref)
        if len(lines_with_id) > 1:   # TM-06: never guess which of two tasks was meant; write nothing
            raise BrainError(f"{len(lines_with_id)} open next actions carry id {ref} (lines "
                             f"{', '.join(str(i + 1) for i in lines_with_id)}). Nothing was changed; "
                             "make the ids different in Next Actions (brain check lists them as AS-03), then report again.")
        hits = [x for x in open_ if x.id and x.id == ref]
        if not hits:
            raise BrainError(f"No open task with id {ref} at this level. Run brain assigned to see the list.")
        a = hits[0]
    thinking.step("Check the level", f"the task is at level {a.level}, within the run's ceiling {max_level or 'any'}")
    p = brain.path("next_actions")
    lines = notes.read(p).splitlines()
    lines[a.line] = lines[a.line].replace("- [ ]", "- [x]", 1).rstrip() + f" · done {brain.today:%Y-%m-%d}"
    notes.write(p, "\n".join(lines) + "\n")
    thinking.step("Check it off", f"line {a.line + 1} of {brain.rel(p)} · done {brain.today:%Y-%m-%d}", lane="action")
    task = plain_text(brain, a.text)
    channel = brain.assistant["result_channel"]
    notes.append(brain.path("inbox"), f"- [{brain.stamp}] ({channel}) Result \"{task}\": {result}\n",
                 brain.cfg["files"]["inbox_header"])
    thinking.step("Send the result to the Inbox", f"channel {channel}; it goes no further than fleeting until the "
                  "owner clarifies it", lane="inbox")
    thinking.outcome("reported; the result is in the Inbox")
    return task
