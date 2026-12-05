"""The shared write guard (tools/brain/guard.py) and the Claude Code hook that runs it
(integrations/claude-code/write_guard.py). Moved here from the Javis OS plugin test when that adapter was removed (FR-15).
Run: python3 -m unittest discover -s tests"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_brain import REPO, BrainTestCase  # noqa: E402

from brain import guard  # noqa: E402

PLATFORM_WRITE = "platform_write_file"
PLATFORM_EDIT = "platform_edit_file"


class GuardTest(BrainTestCase):
    def check(self, path: str, tool: str = PLATFORM_WRITE, **extra) -> str | None:
        """The guard's reason for a platform that passes its own write tool names, or None."""
        return guard.block_reason(self.brain(), tool, {"path": path, **extra}, self.tmp,
                                  write_tools=(PLATFORM_WRITE, PLATFORM_EDIT))

    def add_tasks(self, *lines: str) -> None:
        p = self.vault / "10-Action/11-next-actions.md"
        p.write_text(p.read_text(encoding="utf-8") + "".join(f"{line}\n" for line in lines), encoding="utf-8")

    def test_blocks_protected_paths(self):
        self.assertIn("permanent", self.check("vault/30-Knowledge/permanent/new-idea.md"))
        self.assertIn("G1", self.check(str(self.vault / "00-Inbox/agent/x.md")))
        self.assertIn("Templates", self.check("vault/_templates/source-record.md", PLATFORM_EDIT))
        self.assertIn("permanent", self.check("vault/30-Knowledge/fleeting/../permanent/a.md"))

    def test_lets_other_writes_through(self):
        self.assertIsNone(self.check("vault/30-Knowledge/fleeting/idea.md"))
        self.assertIsNone(self.check("memory/facts/a.md"))
        self.assertIsNone(self.check("vault/30-Knowledge/permanent/a.md", "platform_read_file"))

    def test_only_listed_write_tools_are_guarded(self):
        args = {"path": "vault/30-Knowledge/permanent/a.md"}
        self.assertIsNone(guard.block_reason(self.brain(), PLATFORM_WRITE, args, self.tmp))   # not passed: not a write tool
        self.assertIn("permanent", guard.block_reason(self.brain(), "Write", args, self.tmp))  # Claude Code's own names
        self.assertIn("permanent", guard.block_reason(self.brain(), "mcp__x__Edit", args, self.tmp))

    def test_blocks_self_assignment(self):
        na = "vault/10-Action/11-next-actions.md"
        self.add_tasks("- [ ] Call mum", "- [ ] Look up the schedule · @agent:suggest · assigned 2026-10-20")
        self.assertIn("brain assign", self.check(na, PLATFORM_EDIT, old_string="- [ ] Call mum",
                                                 new_string="- [ ] Call mum · @agent:auto"))
        self.assertIn("brain assign", self.check(na, PLATFORM_EDIT, old_string="@agent:suggest",
                                                 new_string="@agent:full"))
        current = (self.tmp / na).read_text(encoding="utf-8")
        self.assertIn("brain assign", self.check(na, content=current + "- [ ] New · @agent:auto\n"))
        self.assertIsNone(self.check(na, content=current + "- [ ] New, no label\n"))
        self.assertIsNone(self.check(na, PLATFORM_EDIT, old_string="- [ ] Look up", new_string="- [x] Look up"))

    def test_blocks_the_graph_files(self):
        self.assertIn("Templates and logs", self.check("vault/_kg/triples.jsonl"))

    def test_paths_from_config(self):
        (self.tmp / "brain.toml").write_text(
            '[brain]\nvault = "vault"\n[assistant.guard]\nprotected = ["permanent", "inbox_agent", "maps"]\n',
            encoding="utf-8")
        self.assertIn("reserved", self.check("vault/40-Maps/moc.md"))


class ClaudeHookTest(BrainTestCase):
    def hook(self, event: dict) -> subprocess.CompletedProcess:
        script = self.tmp / "integrations/claude-code/write_guard.py"
        script.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO / "integrations/claude-code/write_guard.py", script)
        shutil.copytree(REPO / "tools", self.tmp / "tools", ignore=shutil.ignore_patterns("__pycache__"),
                        dirs_exist_ok=True)
        return subprocess.run([sys.executable, str(script)], input=json.dumps({"cwd": str(self.tmp), **event}),
                              capture_output=True, text=True, encoding="utf-8")

    def test_blocks_permanent_and_self_assignment(self):
        r = self.hook({"tool_name": "Write", "tool_input": {"file_path": str(self.vault / "30-Knowledge/permanent/a.md")}})
        self.assertEqual(r.returncode, 2)
        self.assertIn("permanent", r.stderr)
        r = self.hook({"tool_name": "Edit", "tool_input": {
            "file_path": str(self.vault / "10-Action/11-next-actions.md"),
            "old_string": "## Tasks", "new_string": "## Tasks\n- [ ] X · @agent:full"}})
        self.assertEqual(r.returncode, 2)
        self.assertIn("brain assign", r.stderr)

    def test_lets_other_tools_through(self):
        self.assertEqual(self.hook({"tool_name": "Edit", "tool_input": {
            "file_path": str(self.vault / "30-Knowledge/fleeting/a.md")}}).returncode, 0)
        self.assertEqual(self.hook({"tool_name": "Read", "tool_input": {
            "file_path": str(self.vault / "30-Knowledge/permanent/a.md")}}).returncode, 0)

    def test_hook_arguments_for_a_multi_edit(self):
        sys.path.insert(0, str(REPO / "integrations/claude-code"))
        import write_guard
        args = write_guard.hook_args({"file_path": "x.md", "edits": [{"old_string": "a", "new_string": "b"},
                                                                     {"old_string": "c", "new_string": "d"}]})
        self.assertEqual((args["old_string"], args["new_string"]), ("a\nc", "b\nd"))


if __name__ == "__main__":
    unittest.main()
