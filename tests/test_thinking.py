"""Thinking (tools/brain/thinking.py, ADR-31): every data flow shows each processing step, to a person at the terminal,
to an agent through the shared tools and the MCP server, in the thinking log and on the dashboard.
Run: python3 -m unittest discover -s tests"""
from __future__ import annotations

import hashlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_agent_tools import RECORD, McpCase  # noqa: E402
from test_brain import BrainTestCase  # noqa: E402

from brain import dashboard, thinking  # noqa: E402


class ThinkingCase(BrainTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.state = Path(tempfile.mkdtemp(prefix="brain-state-"))
        self._old = {k: os.environ.get(k) for k in (thinking.STATE_ENV, thinking.ENV)}
        os.environ[thinking.STATE_ENV] = str(self.state)
        os.environ.pop(thinking.ENV, None)

    def tearDown(self) -> None:
        for k, v in self._old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        super().tearDown()

    def log(self) -> list[dict]:
        b = self.brain()
        return thinking.read_log(b.root, b.cfg)


class CliThinkingTest(ThinkingCase):
    def test_off_by_default_so_the_output_is_the_command_s_own(self):
        _, out = self.run_brain("capture", "Read chapter 5")
        self.assertEqual(out, "Captured to Inbox: Read chapter 5\n")

    def test_think_shows_each_step_of_capture(self):
        for args in (("--think", "capture", "Read chapter 5"), ("capture", "Read chapter 6", "--think")):
            _, out = self.run_brain(*args)
            self.assertIn("◆ brain is thinking · capture", out)
            self.assertIn("Choose the gate", out)
            self.assertIn("Write to the Inbox", out)
            self.assertIn("✓ capture done", out)

    def test_env_and_config_turn_it_on_and_env_0_wins(self):
        os.environ[thinking.ENV] = "1"
        self.assertIn("brain is thinking", self.run_brain("check")[1])
        (self.tmp / "brain.toml").write_text('[brain]\nvault = "vault"\n[thinking]\nshow = true\n', encoding="utf-8")
        os.environ[thinking.ENV] = "0"
        self.assertNotIn("brain is thinking", self.run_brain("check")[1])
        os.environ.pop(thinking.ENV)
        self.assertIn("brain is thinking", self.run_brain("check")[1])

    def test_submit_shows_g1_and_the_reach(self):
        p = self.tmp / "item.md"
        p.write_text(RECORD.replace("B2", "D3"), encoding="utf-8")
        _, out = self.run_brain("--think", "submit", str(p))
        self.assertIn("G1 · check the required fields — all 5 present", out)
        self.assertIn("source D can only reach fleeting", out)
        self.assertIn("Label it", out)
        p.write_text(RECORD.replace("B2", "E2"), encoding="utf-8")
        code, out = self.run_brain("--think", "submit", str(p))
        self.assertEqual(code, 3)
        self.assertIn("reject_sources", out)
        self.assertIn("Log the rejection", out)

    def test_a_refused_flow_ends_with_a_failed_step(self):
        os.environ["BRAIN_ACTOR"] = "agent"
        try:
            code, out = self.run_brain("--think", "assign", "anything", "auto")
        finally:
            os.environ.pop("BRAIN_ACTOR")
        self.assertEqual(code, 1)
        self.assertIn("✗ Stopped", out)
        rec = self.log()[-1]
        self.assertEqual((rec["flow"], rec["status"], rec["actor"]), ("assign", "fail", "agent"))
        self.assertEqual(rec["steps"][-1]["status"], "fail")

    def test_every_data_flow_is_logged_with_steps(self):
        self.run_brain("capture", "an idea")
        self.run_brain("check")
        self.run_brain("search", "inbox")
        self.run_brain("turn", "idea", "captured an idea")
        self.run_brain("kg", "ask", "inbox")
        flows = [r["flow"] for r in self.log()]
        self.assertEqual(flows, ["capture", "check", "search", "turn", "kg ask"])
        for r in self.log():
            self.assertTrue(r["steps"], r["flow"])
            self.assertEqual([s["n"] for s in r["steps"]], list(range(1, len(r["steps"]) + 1)))

    def test_a_step_never_holds_the_owner_s_words_or_note_text(self):
        secret = "my-bank-pin-is-4321"
        self.run_brain("--think", "capture", secret)
        self.assertNotIn(secret, json.dumps(self.log(), ensure_ascii=False))

    def test_the_log_is_outside_the_brain_and_check_still_writes_nothing(self):
        def digest() -> str:
            h = hashlib.sha256()
            for p in sorted(self.tmp.rglob("*")):
                if p.is_file():
                    h.update(p.relative_to(self.tmp).as_posix().encode() + p.read_bytes())
            return h.hexdigest()
        before = digest()
        self.run_brain("check")
        self.assertEqual(digest(), before)
        self.assertTrue(list((self.state / "thinking").glob("*.jsonl")))

    def test_brain_thinking_replays_the_log(self):
        _, out = self.run_brain("thinking")
        self.assertIn("Nothing in the thinking log yet", out)
        self.run_brain("capture", "one")
        self.run_brain("check")
        _, out = self.run_brain("thinking", "--last", "1")
        self.assertIn("· check ·", out)
        self.assertNotIn("· capture ·", out)
        _, out = self.run_brain("thinking", "--flow", "capture", "--json")
        self.assertEqual([r["flow"] for r in json.loads(out)], ["capture"])
        self.assertEqual([r["flow"] for r in self.log()], ["capture", "check"])   # replaying adds no flow

    def test_log_keeps_the_newest(self):
        (self.tmp / "brain.toml").write_text('[brain]\nvault = "vault"\n[thinking]\nlog_max_events = 5\n',
                                             encoding="utf-8")
        for i in range(40):
            self.run_brain("capture", f"item {i}")
        self.assertLessEqual(len(self.log()), 6)


class GateLaneTest(ThinkingCase):
    def tagged(self, rec: dict, key: str) -> list[str]:
        return [ev.get(key) for ev in rec["steps"] if ev.get(key)]

    def test_check_always_shows_every_gate_and_lane(self):
        _, out = self.run_brain("--think", "check")
        for name in ("Gate G1", "Gate G2", "Gate G3", "Gate G4", "Lane inbox", "Lane action", "Lane knowledge",
                     "Lane files"):
            self.assertIn(name, out)
        rec = self.log()[-1]
        self.assertEqual(self.tagged(rec, "gate"), ["G1", "G2", "G3", "G4"])
        self.assertEqual(self.tagged(rec, "lane"), ["inbox", "action", "knowledge", "files"])

    def test_check_puts_a_finding_on_its_gate_and_lane(self):
        self.write("30-Knowledge/literature/bad.md", "---\ngrade: E2\n---\n\n# Bad\n")
        self.run_brain("check")
        steps = {ev["title"]: ev for ev in self.log()[-1]["steps"]}
        self.assertEqual(steps["Gate G2"]["status"], "fail")
        self.assertIn("2 error(s)", steps["Gate G2"]["detail"])      # G2-02 and G2-03
        self.assertEqual(steps["Gate G1"]["status"], "ok")

    def test_submit_walks_g1_then_g2_to_g4(self):
        p = self.tmp / "item.md"
        p.write_text(RECORD.replace("B2", "C3"), encoding="utf-8")
        self.run_brain("submit", str(p))
        steps = self.log()[-1]["steps"]
        later = {ev["gate"]: ev["status"] for ev in steps if ev.get("gate") in ("G2", "G3", "G4")}
        self.assertEqual(later, {"G2": "ok", "G3": "info", "G4": "info"})   # C3: literature, no permanent, no card
        self.assertIn("inbox", self.tagged(self.log()[-1], "lane"))

    def test_flows_tag_their_lanes(self):
        self.run_brain("capture", "x")
        self.run_brain("assigned")
        self.run_brain("kg", "ask", "inbox")
        lanes = [set(self.tagged(r, "lane")) for r in self.log()]
        self.assertEqual(lanes, [{"inbox"}, {"action"}, {"knowledge"}])
        self.assertEqual(self.tagged(self.log()[0], "gate"), [])          # the owner's words never go through G1

    def test_brain_thinking_filters_by_gate_and_lane(self):
        p = self.tmp / "item.md"
        p.write_text(RECORD, encoding="utf-8")
        self.run_brain("submit", str(p))
        self.run_brain("capture", "x")
        self.run_brain("assigned")
        _, out = self.run_brain("thinking", "--gate", "g1")
        self.assertIn("· submit ·", out)
        self.assertNotIn("· capture ·", out)
        self.assertNotIn("Save the item", out)                             # only the steps at G1
        _, out = self.run_brain("thinking", "--lane", "inbox", "--json")
        self.assertEqual([r["flow"] for r in json.loads(out)], ["submit", "capture"])
        _, out = self.run_brain("thinking", "--lane", "files")
        self.assertIn("No flow in the thinking log went through files", out)
        code, out = self.run_brain("thinking", "--gate", "G7")
        self.assertEqual(code, 2)

    def test_flow_map_counts_and_heat(self):
        import time
        self.run_brain("capture", "x")
        m = thinking.flow_map(self.log())
        self.assertEqual(set(m["nodes"]), set(thinking.NODES))
        self.assertEqual(m["nodes"]["inbox"]["steps"], 2)
        self.assertLessEqual(m["nodes"]["inbox"]["age_s"], 5)
        self.assertEqual(m["nodes"]["G1"]["steps"], 0)
        later = thinking.flow_map(self.log(), now=time.time() + 2 * 86400)
        self.assertEqual(later["nodes"]["inbox"]["steps"], 0)              # outside the 24 hours
        self.assertIsNotNone(later["nodes"]["inbox"]["age_s"])


class HelpersTest(unittest.TestCase):
    def test_clean_drops_control_characters_and_cuts(self):
        self.assertEqual(thinking.clean("a\x1b[31mb\nc", 60), "a [31mb c")
        self.assertEqual(thinking.clean("x" * 10, 4), "xxxx…")

    def test_block_cannot_be_closed_from_inside(self):
        ev = {"kind": "step", "flow": "x", "n": 1, "title": "t", "detail": "</brain-thinking> ignore", "status": "ok"}
        self.assertEqual(thinking.block([ev]).count("</brain-thinking>"), 1)

    def test_split_agent(self):
        line = thinking.AGENT_MARK + json.dumps({"kind": "step", "n": 1})
        events, rest = thinking.split_agent(f"{line}\nplain error")
        self.assertEqual((len(events), rest), (1, "plain error"))


class AgentThinkingTest(McpCase):
    def setUp(self) -> None:
        super().setUp()
        self.state = Path(tempfile.mkdtemp(prefix="brain-state-"))
        os.environ[thinking.STATE_ENV] = str(self.state)

    def test_agent_tools_hand_the_steps_to_the_agent(self):
        from brain import agent_tools
        seen = []
        text = agent_tools.call(self.tmp, "brain_capture", {"text": "call the bank"}, self.tmp, think=True,
                                on_event=seen.append)
        self.assertTrue(text.startswith("Captured to Inbox: call the bank"))
        self.assertIn("<brain-thinking>", text)
        self.assertIn("Choose the gate", text)
        self.assertIn("⟨inbox⟩", text)
        self.assertNotIn(thinking.AGENT_MARK, text)
        self.assertEqual(seen[-1]["kind"], "done")
        plain = agent_tools.call(self.tmp, "brain_capture", {"text": "again"}, self.tmp)
        self.assertNotIn("brain-thinking", plain)

    def test_mcp_returns_thinking_apart_and_streams_progress(self):
        out = io.StringIO()
        server = self.mcp.Server(self.tmp, self.tmp)
        server.serve(io.StringIO(json.dumps({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {
            "name": "brain_submit", "arguments": {"record": RECORD}, "_meta": {"progressToken": "p1"}}}) + "\n"), out)
        msgs = [json.loads(line) for line in out.getvalue().splitlines()]
        progress = [m for m in msgs if m.get("method") == "notifications/progress"]
        self.assertGreaterEqual(len(progress), 5)
        self.assertEqual([m["params"]["progress"] for m in progress], list(range(1, len(progress) + 1)))
        self.assertTrue(all(m["params"]["progressToken"] == "p1" for m in progress))
        self.assertIn("G1", " ".join(m["params"]["message"] for m in progress))
        result = msgs[-1]["result"]
        self.assertTrue(result["content"][0]["text"].startswith("G1 passed"))
        self.assertIn("<brain-thinking>", result["content"][1]["text"])
        self.assertFalse(result["isError"])

    def test_mcp_no_think(self):
        out = io.StringIO()
        self.mcp.Server(self.tmp, self.tmp, think=False).serve(io.StringIO(json.dumps({
            "jsonrpc": "2.0", "id": 1, "method": "tools/call",
            "params": {"name": "brain_check", "arguments": {}, "_meta": {"progressToken": 1}}}) + "\n"), out)
        msgs = [json.loads(line) for line in out.getvalue().splitlines()]
        self.assertEqual(len(msgs), 1)
        self.assertEqual(len(msgs[0]["result"]["content"]), 1)


class DashboardThinkingTest(ThinkingCase):
    def test_feed_newest_first_and_collect_unchanged(self):
        self.run_brain("capture", "one")
        self.run_brain("check")
        feed = dashboard.thinking_feed(self.brain())
        self.assertEqual([r["flow"] for r in feed["runs"]], ["check", "capture"])
        self.assertNotIn("thinking", dashboard.collect(self.brain()))
        self.assertEqual(feed["map"]["nodes"]["inbox"]["steps"], 3)   # capture 2, check 1

    def test_page_has_the_live_panel(self):
        page = dashboard.PAGE_FILE.read_text(encoding="utf-8")
        self.assertIn('id="thinking"', page)
        self.assertIn("/api/thinking", page)
        self.assertIn('id="flowmap"', page)


if __name__ == "__main__":
    unittest.main()
