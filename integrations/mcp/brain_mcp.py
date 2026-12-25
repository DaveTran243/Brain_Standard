#!/usr/bin/env python3
"""The brain as an MCP server (stdio), for every agent platform that speaks the Model Context Protocol.

Claude Desktop and Claude Code, Codex, Gemini CLI, Cursor, Windsurf, Kiro, Cline, Goose, OpenClaw, Hermes Agent
and others start this script as a subprocess and call its tools. The tools are the brain's shared
agent tools (tools/brain/agent_tools.py): recall from the knowledge graph, remember a turn, capture the owner's words,
submit facts through G1, take and report assigned work. Every call runs the brain CLI with BRAIN_ACTOR=agent, so the
rules are the same as everywhere else; there is no tool to assign work.

    python integrations/mcp/brain_mcp.py [--root <brain>] [--read-only]

--root      the brain folder holding brain.toml (default: BRAIN_ROOT, else the repository this script lives in)
--read-only the suggest level: only the tools a level-suggest run may use. Despite the name it is not read-only: it
            lists the read tools plus brain_submit and brain_report, which write to the Inbox, inbox_agent and Next
            Actions. A tool's readOnlyHint says whether that tool writes (agent_tools.TOOLS "writes")

Newline-delimited JSON-RPC 2.0 on stdin/stdout, as the MCP stdio transport specifies. Standard library only.
Logs go to stderr; stdout carries protocol messages only.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools"))

from brain import agent_tools, thinking  # noqa: E402
from brain.config import defaults  # noqa: E402

__version__ = defaults()["brain"]["version"]

PROTOCOL_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
INSTRUCTIONS = ("A second brain (Brain_Standard). Each tool result may end with a <brain-thinking> part: the steps the "
                "brain went through to process the call (gate G1, the lane, the rules, the graph walk). Show those "
                "steps to the owner as the brain's thinking, in order. Before answering, call brain_recall with the request to read what "
                "the brain already holds, and brain_search or brain_read to find the notes themselves (cite path:line; check with brain_cite_check). The owner's words go in verbatim through brain_capture; facts you looked up "
                "go through brain_submit with a source record (gate G1). After answering, call brain_remember with the "
                "owner's message and a one-line summary, and close the turn with brain_turn. Only the owner assigns "
                "work: follow up only on tasks brain_assigned lists, never above their level. Every script you generate is saved "
                "with brain_script_save, one variant per OS (linux, rhel, macos, windows); look in brain_scripts first.")


def thinking_on(home: Path) -> bool:
    """[thinking] agents of the brain at home: whether tool results carry the brain's thinking (default yes)."""
    try:
        from brain.config import open_brain
        return bool(open_brain(home).cfg["thinking"]["agents"])
    except Exception:  # noqa: BLE001 - a brain.toml that cannot be read keeps the default
        return True


class Server:
    def __init__(self, root: Path, home: Path, read_only: bool = False, think: bool | None = None, notify=None):
        self.root, self.home = root, home
        self.mode = "readonly" if read_only else "safe"
        self.tools = [t for t in agent_tools.TOOLS if agent_tools.allowed(t, self.mode)]
        self.think = thinking_on(home) if think is None else think
        self.notify = notify        # writes one JSON-RPC notification (progress) to the client; set by serve()

    def handle(self, msg: dict) -> dict | None:
        """One JSON-RPC message in, one response out (None for a notification)."""
        method, mid = msg.get("method"), msg.get("id")
        if mid is None:   # notifications/initialized, notifications/cancelled…: nothing to answer
            return None
        try:
            result = self.dispatch(method, msg.get("params") or {})
        except KeyError as e:
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"Method not found: {e}"}}
        except (TypeError, ValueError) as e:
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": f"Invalid params: {e}"}}
        return {"jsonrpc": "2.0", "id": mid, "result": result}

    def dispatch(self, method: str, params: dict) -> dict:
        if method == "initialize":
            asked = params.get("protocolVersion")
            return {"protocolVersion": asked if asked in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0],
                    "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": {"name": "brain-standard", "version": __version__},
                    "instructions": INSTRUCTIONS}
        if method == "ping":
            return {}
        if method == "tools/list":
            return {"tools": [{"name": t["name"], "description": t["description"], "inputSchema": t["schema"],
                               "annotations": {"readOnlyHint": not t["writes"]}} for t in self.tools]}
        if method == "tools/call":
            name = params.get("name")
            if name not in {t["name"] for t in self.tools}:
                return {"content": [{"type": "text", "text": f"Unknown tool or not allowed here: {name}"}],
                        "isError": True}
            token = (params.get("_meta") or {}).get("progressToken")
            on_event = self._progress(token) if self.think and token is not None and self.notify else None
            text, events = agent_tools.call_full(self.root, name, params.get("arguments") or {}, self.home, self.think,
                                                 on_event)
            failed = text.startswith(("ERROR", "[exit code"))
            content = [{"type": "text", "text": text}]
            if events:   # the brain's thinking, apart from the result, so the client shows it as its own part
                content.append({"type": "text", "text": thinking.block(events)})
            return {"content": content, "isError": failed}
        raise KeyError(method)

    def _progress(self, token):
        """Each thinking step, as it happens, as an MCP progress notification: clients show it while the tool runs."""
        count = [0]

        def on_event(ev: dict) -> None:
            count[0] += 1
            self.notify({"jsonrpc": "2.0", "method": "notifications/progress",
                         "params": {"progressToken": token, "progress": count[0],
                                    "message": f"brain · {thinking.clean(ev.get('flow', ''), 30)} · "
                                               + thinking.event_line(ev)}})
        return on_event

    def serve(self, stdin=sys.stdin, stdout=sys.stdout) -> None:
        def notify(msg: dict) -> None:
            stdout.write(json.dumps(msg, ensure_ascii=False) + "\n")
            stdout.flush()
        if self.notify is None:
            self.notify = notify
        for line in stdin:
            line = line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                reply = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
            else:
                batch = msg if isinstance(msg, list) else [msg]
                replies = [r for r in (self.handle(m) for m in batch if isinstance(m, dict)) if r]
                reply = replies if isinstance(msg, list) else (replies[0] if replies else None)
            if reply:
                stdout.write(json.dumps(reply, ensure_ascii=False) + "\n")
                stdout.flush()


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="The brain as an MCP server (stdio).")
    p.add_argument("--root", help="the brain folder holding brain.toml (default: BRAIN_ROOT, else this repository)")
    p.add_argument("--read-only", action="store_true",
                   help="the suggest level (the flag keeps its old name): the read tools plus brain_submit and brain_report, "
                        "which write to the Inbox and Next Actions")
    p.add_argument("--no-think", action="store_true",
                   help="tool results without the brain's thinking (default: [thinking] agents of the brain)")
    a = p.parse_args(argv)
    if a.root:
        os.environ["BRAIN_ROOT"] = str(Path(a.root).resolve())
    found = agent_tools.locate(REPO)
    if found is None:
        print(f"brain_mcp: no brain.toml at {a.root or REPO}", file=sys.stderr)
        return 2
    for stream in (sys.stdin, sys.stdout):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    root, home = found
    print(f"brain_mcp: serving {home}" + (" (suggest level)" if a.read_only else ""), file=sys.stderr)
    Server(root, home, a.read_only, think=False if a.no_think else None).serve()
    return 0


if __name__ == "__main__":
    sys.exit(main())
