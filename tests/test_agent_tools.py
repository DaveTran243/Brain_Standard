"""The brain's shared agent tools (tools/brain/agent_tools.py): what every integration, the MCP server included, runs.
Moved here from the Javis OS plugin test when that adapter was removed (FR-15).
Run: python3 -m unittest discover -s tests"""
from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_brain import REPO, BrainTestCase  # noqa: E402

from brain import agent_tools  # noqa: E402

RECORD = """---
source: https://example.org/article
retrieved: 2026-10-20
archived: https://web.archive.org/example
grade: B2
verification: "checked against the original"
---

# A claim brought in by an agent
"""


class AgentToolsCase(BrainTestCase):
    """The standard brain plus its own copy of the package, so each tool runs the CLI in a child process."""

    def setUp(self) -> None:
        super().setUp()
        shutil.copytree(REPO / "tools", self.tmp / "tools", ignore=shutil.ignore_patterns("__pycache__"))

    def call(self, name: str, args: dict | None = None) -> str:
        return agent_tools.call(self.tmp, name, args or {}, self.tmp)

    def inbox(self) -> str:
        return self.read("00-Inbox/Inbox.md")

    def add_tasks(self, *lines: str) -> Path:
        p = self.vault / "10-Action/11-next-actions.md"
        p.write_text(p.read_text(encoding="utf-8") + "".join(f"{line}\n" for line in lines), encoding="utf-8")
        return p


class SharedToolsTest(AgentToolsCase):
    def test_tools_and_their_levels(self):
        names = [t["name"] for t in agent_tools.TOOLS]
        self.assertEqual(len(names), len(set(names)))
        self.assertNotIn("brain_assign", names)
        for name in ("brain_recall", "brain_submit", "brain_check", "brain_weekly", "brain_assigned", "brain_report"):
            self.assertEqual(agent_tools.BY_NAME[name]["min_mode"], "readonly", name)
        for name in ("brain_capture", "brain_turn", "brain_remember"):
            self.assertEqual(agent_tools.BY_NAME[name]["min_mode"], "safe", name)
        self.assertTrue(agent_tools.allowed(agent_tools.BY_NAME["brain_capture"], "safe"))
        self.assertFalse(agent_tools.allowed(agent_tools.BY_NAME["brain_capture"], "readonly"))

    def test_unknown_tool(self):
        self.assertTrue(self.call("brain_assign", {}).startswith("ERROR: unknown tool"))

    def test_capture_default_channel_and_given_channel(self):
        out = self.call("brain_capture", {"text": "call the accountant"})
        self.assertIn("Captured to Inbox", out)
        self.assertIn("(hand) call the accountant", self.inbox())
        self.call("brain_capture", {"text": "buy milk", "channel": "telegram"})
        self.assertIn("(telegram) buy milk", self.inbox())
        self.assertTrue(self.call("brain_capture", {}).startswith("ERROR"))

    def test_submit_from_record_text_leaves_no_file(self):
        out = self.call("brain_submit", {"record": RECORD, "name": "printer price"})
        self.assertIn("G1 passed", out)
        items = self.agent_items()
        self.assertEqual(len(items), 1)
        self.assertIn("printer-price", items[0].name)
        self.assertEqual(sorted(p.name for p in self.tmp.iterdir()), ["brain.toml", "tools", "vault"])

    def test_submit_rejected_and_returned(self):
        self.assertIn("[exit code 3]", self.call("brain_submit", {"record": RECORD.replace("B2", "E2")}))
        (self.tmp / "bare.md").write_text("# no record\n", encoding="utf-8")
        out = self.call("brain_submit", {"file": "bare.md"})
        self.assertIn("[exit code 2]", out)
        self.assertIn("G1 returned", out)
        self.assertTrue(self.call("brain_submit", {}).startswith("ERROR"))

    def test_check_turn_weekly(self):
        self.assertIn("Vault is clean", self.call("brain_check"))
        self.assertIn("Brain: idea · tried the tools", self.call("brain_turn", {"type": "idea", "summary": "tried the tools"}))
        self.assertIn("[exit code 2]", self.call("brain_turn", {"type": "viec", "summary": "x"}))
        self.assertIn("Metrics · 2026-W43", self.call("brain_weekly"))

    def test_assigned_and_report(self):
        self.add_tasks("- [ ] Compare printer prices · @agent:suggest · assigned 2026-10-20",
                       "- [ ] Send the quote · @agent:full")
        self.assertNotIn("Send the quote", self.call("brain_assigned", {"max_level": "suggest"}))
        out = self.call("brain_report", {"number": 1, "result": "three quotes in drafts/", "max_level": "suggest"})
        self.assertIn("Done: Compare printer prices", out)
        self.assertIn("(assistant) Result", self.inbox())
        self.assertIn("Only the brain's owner assigns", agent_tools.run(self.tmp, ["assign", "Send the quote", "auto"], self.tmp))
        self.assertTrue(self.call("brain_report", {"result": "x"}).startswith("ERROR"))

    def test_not_a_brain(self):
        empty = Path(tempfile.mkdtemp())
        try:
            self.assertIsNone(agent_tools.locate(empty))
        finally:
            shutil.rmtree(empty)
