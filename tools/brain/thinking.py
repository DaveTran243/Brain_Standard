"""Thinking: every data flow through the brain shows, step by step, how it is being processed (ADR-31).

A flow is one run of a command: capture, submit (G1), check, turn, assign, report, recall, remember, search, read…
While it runs, each processing step is recorded: what the brain is doing, what it decided and why. The steps are

- shown live on stderr when thinking is on (`brain --think …`, BRAIN_THINK=1, or [thinking] show = true), so a person
  at the terminal watches the brain think;
- handed to an agent as JSON lines on stderr when BRAIN_THINK=agent, which the shared agent tools turn into a
  <brain-thinking> block in the tool result and into live MCP progress messages, so every AI client shows them while
  the tool runs;
- appended to the thinking log, which `brain thinking` replays and the dashboard's Thinking panel follows live. The
  log lives outside the brain, in the user's state folder (BRAIN_STATE_DIR, else XDG_STATE_HOME or ~/.local/state,
  on Windows LOCALAPPDATA; then brain/thinking/<brain>-<hash>.jsonl), so a command that only reads still writes
  nothing to the brain and nothing there is ever committed. [thinking] log_file puts it somewhere else.

A step says what was decided, never what a note says: details are counts, paths, grades, levels and the reason for a
decision. Text from a note or the owner's words is never copied into a step, and any value is cut and stripped of
control characters, as findings are (TM-02). Thinking never changes what a command does or prints on stdout, and a
failure to show or log a step never fails the command.
"""
from __future__ import annotations

import contextvars
import hashlib
import json
import os
import sys
import time
import unicodedata
import uuid
from contextlib import contextmanager
from pathlib import Path

STATE_ENV = "BRAIN_STATE_DIR"     # where the thinking log of every brain is kept (default: the user's state folder)
ENV = "BRAIN_THINK"                 # 1/true/on: show on stderr · agent: JSON lines for the agent tools · 0/off: never
AGENT_MARK = "@@brain-think "       # prefix of a step line in agent mode; the agent tools take these lines out
STATUSES = ("ok", "info", "warn", "fail")
ICONS = {"ok": "▸", "info": "·", "warn": "!", "fail": "✗"}
DROPPED = {"Cc", "Cf", "Zl", "Zp"}

_active: contextvars.ContextVar["Flow | None"] = contextvars.ContextVar("brain_thinking_flow", default=None)


def settings(cfg: dict) -> dict:
    base = {"show": False, "log": True, "log_file": "", "log_max_events": 2000,
            "max_value_chars": 60, "replay_runs": 10}
    return {**base, **(cfg.get("thinking") or {})}


def clean(value, limit: int = 60) -> str:
    """A value as a step may show it: control characters dropped, one line, cut to limit with an ellipsis."""
    text = " ".join("".join(" " if unicodedata.category(c) in DROPPED else c for c in str(value)).split())
    return text if len(text) <= limit else text[:limit] + "…"


def mode(cfg: dict, flag: bool | None = None) -> str:
    """'show' (human, stderr), 'agent' (JSON lines, stderr) or 'off'. The env var wins over the flag and the config."""
    env = os.environ.get(ENV, "").strip().lower()
    if env == "agent":
        return "agent"
    if env in ("1", "true", "yes", "on", "show"):
        return "show"
    if env in ("0", "false", "no", "off"):
        return "off"
    if flag:
        return "show"
    return "show" if settings(cfg)["show"] else "off"


class Flow:
    """One run of one data flow, and the steps it went through."""

    def __init__(self, root: Path | None, cfg: dict, name: str, how: str = "off", actor: str = "owner",
                 stream=None):
        self.root, self.cfg, self.name, self.how = root, settings(cfg), name, how
        self.actor = actor
        self.run = uuid.uuid4().hex[:10]
        self.steps: list[dict] = []
        self.started = time.monotonic()
        self.at = time.strftime("%Y-%m-%dT%H:%M:%S")
        self.stream = stream
        self.status, self.outcome = "ok", ""
        self._opened = False

    # -- output
    def _out(self):
        return self.stream or sys.stderr

    def _emit_human(self, text: str) -> None:
        try:
            out = self._out()
            out.write(text + "\n")
            out.flush()
        except (OSError, ValueError):
            pass

    def _emit_agent(self, event: dict) -> None:
        self._emit_human(AGENT_MARK + json.dumps(event, ensure_ascii=False))

    def _open(self) -> None:
        if self._opened:
            return
        self._opened = True
        if self.how == "show":
            self._emit_human(f"◆ brain is thinking · {self.name}")

    # -- steps
    def step(self, title: str, detail: str = "", status: str = "ok") -> None:
        limit = int(self.cfg["max_value_chars"])
        ev = {"run": self.run, "flow": self.name, "n": len(self.steps) + 1, "title": clean(title, 80),
              "detail": clean(detail, max(limit * 2, 40)), "status": status if status in STATUSES else "info",
              "ms": int((time.monotonic() - self.started) * 1000)}
        self.steps.append(ev)
        try:
            if self.how == "show":
                self._open()
                line = f"  {ev['n']:>2} {ICONS[ev['status']]} {ev['title']}"
                self._emit_human(line + (f" — {ev['detail']}" if ev["detail"] else ""))
            elif self.how == "agent":
                self._emit_agent({"kind": "step", **ev})
        except Exception:  # noqa: BLE001 - showing a step never fails the command
            pass

    def finish(self, status: str = "ok", outcome: str = "") -> None:
        ms = int((time.monotonic() - self.started) * 1000)
        record = {"run": self.run, "flow": self.name, "at": self.at, "actor": self.actor, "status": status,
                  "outcome": clean(outcome, 120), "ms": ms, "steps": self.steps}
        try:
            if self.how == "show" and self.steps:
                self._open()
                mark = "✓" if status == "ok" else ("!" if status == "warn" else "✗")
                self._emit_human(f"  {mark} {self.name} {'done' if status != 'fail' else 'stopped'} · "
                                 f"{len(self.steps)} step{'s' if len(self.steps) != 1 else ''} · {ms} ms"
                                 + (f" · {record['outcome']}" if record["outcome"] else ""))
            elif self.how == "agent":
                self._emit_agent({"kind": "done", "run": self.run, "flow": self.name, "status": status,
                                  "outcome": record["outcome"], "ms": ms})
        except Exception:  # noqa: BLE001
            pass
        if self.steps:
            log(self.root, self.cfg, record)


def state_dir() -> Path:
    """The user's state folder for the brain: BRAIN_STATE_DIR, else the platform's per-user state folder."""
    if os.environ.get(STATE_ENV):
        return Path(os.environ[STATE_ENV])
    if os.name == "nt" and os.environ.get("LOCALAPPDATA"):
        return Path(os.environ["LOCALAPPDATA"]) / "brain"
    base = os.environ.get("XDG_STATE_HOME") or str(Path.home() / ".local" / "state")
    return Path(base) / "brain"


def log_path(root: Path | None, cfg: dict) -> Path | None:
    """The thinking log of the brain at root: [thinking] log_file when set (relative to root), else one file per brain
    in the user's state folder, named after the brain folder and a hash of its full path."""
    if root is None:
        return None
    given = str(settings(cfg)["log_file"] or "")
    if given:
        p = Path(given)
        return p if p.is_absolute() else Path(root) / p
    home = Path(root).resolve()
    tag = hashlib.sha1(str(home).encode("utf-8")).hexdigest()[:10]
    name = "".join(c for c in home.name if c.isalnum() or c in "-_")[:40] or "brain"
    return state_dir() / "thinking" / f"{name}-{tag}.jsonl"


def log(root: Path | None, cfg: dict, record: dict) -> None:
    """Append one finished flow to the thinking log; keep the newest log_max_events lines. Never raises."""
    s = cfg if "log_file" in cfg else settings(cfg)
    if not s["log"]:
        return
    p = log_path(root, {"thinking": s})
    if p is None:
        return
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
        keep = int(s["log_max_events"])
        if keep > 0 and p.stat().st_size > 4096:
            lines = p.read_text(encoding="utf-8").splitlines()
            if len(lines) > keep * 1.2:
                p.write_text("\n".join(lines[-keep:]) + "\n", encoding="utf-8", newline="\n")
    except OSError:
        pass


def read_log(root: Path | None, cfg: dict, last: int | None = None, flow: str | None = None) -> list[dict]:
    """The newest finished flows from the thinking log, oldest first."""
    p = log_path(root, cfg)
    if p is None or not p.is_file():
        return []
    out = []
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        if isinstance(rec, dict) and (flow is None or rec.get("flow") == flow):
            out.append(rec)
    return out[-last:] if last else out


# ---------------------------------------------------------------- the active flow

@contextmanager
def flow(root: Path | None, cfg: dict, name: str, how: str = "off", actor: str = "owner", stream=None):
    """Run a block as one flow. A BrainError or any other exception is recorded as a failed last step, then re-raised."""
    f = Flow(root, cfg, name, how, actor, stream)
    token = _active.set(f)
    try:
        yield f
    except BaseException as e:
        msg = str(e).splitlines()[0] if str(e) else type(e).__name__
        if not isinstance(e, (KeyboardInterrupt, SystemExit)):
            f.step("Stopped", msg, "fail")
        f.finish("fail", msg)
        raise
    else:
        f.finish(f.status, f.outcome)
    finally:
        _active.reset(token)


def current() -> Flow | None:
    return _active.get()


def step(title: str, detail: str = "", status: str = "ok") -> None:
    """Record a step of the flow that is running; nothing happens outside a flow."""
    f = _active.get()
    if f is not None:
        f.step(title, detail, status)


def outcome(text: str, status: str = "ok") -> None:
    """Set the one-line outcome the flow ends with."""
    f = _active.get()
    if f is not None:
        f.outcome, f.status = text, status


# ---------------------------------------------------------------- the agent side

def split_agent(stderr: str) -> tuple[list[dict], str]:
    """(thinking events, the rest of stderr) from the stderr of a run made with BRAIN_THINK=agent."""
    events, rest = [], []
    for line in stderr.splitlines():
        if line.startswith(AGENT_MARK):
            try:
                ev = json.loads(line[len(AGENT_MARK):])
            except ValueError:
                continue
            if isinstance(ev, dict):
                events.append(ev)
        else:
            rest.append(line)
    return events, "\n".join(rest)


def event_line(ev: dict) -> str:
    """One event as a line of text, for progress messages and the <brain-thinking> block."""
    if ev.get("kind") == "done":
        return f"{'✓' if ev.get('status') == 'ok' else '✗'} {clean(ev.get('flow', ''), 30)} " \
               f"{'done' if ev.get('status') != 'fail' else 'stopped'} · {ev.get('ms', 0)} ms" + \
               (f" · {clean(ev.get('outcome', ''), 120)}" if ev.get("outcome") else "")
    icon = ICONS.get(ev.get("status"), "·")
    detail = clean(ev.get("detail", ""), 140)
    return f"{ev.get('n', '?')}. {icon} {clean(ev.get('title', ''), 80)}" + (f" — {detail}" if detail else "")


def block(events: list[dict]) -> str:
    """The <brain-thinking> block an agent's tool result starts with: how the brain processed the call."""
    if not events:
        return ""
    flows = {clean(e.get("flow", ""), 30) for e in events if e.get("flow")}
    head = f"How the brain processed this call ({', '.join(sorted(flows)) or 'flow'}), step by step. " \
           "Show these steps to the owner as the brain's thinking."
    body = "\n".join(event_line(e) for e in events)
    return f"<brain-thinking>\n{head}\n{body.replace('</brain-thinking', '</brain_thinking')}\n</brain-thinking>"


def render_record(rec: dict) -> str:
    """A finished flow from the log, as text for brain thinking."""
    mark = {"ok": "✓", "warn": "!", "fail": "✗"}.get(rec.get("status"), "·")
    head = f"{mark} {clean(rec.get('at', ''), 19).replace('T', ' ')} · {clean(rec.get('flow', ''), 30)} · " \
           f"{clean(rec.get('actor', ''), 10)} · {rec.get('ms', 0)} ms" + \
           (f" · {clean(rec.get('outcome', ''), 120)}" if rec.get("outcome") else "")
    lines = [head]
    for ev in rec.get("steps") or []:
        lines.append("   " + event_line(ev))
    return "\n".join(lines)
