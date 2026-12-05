"""Task ids (M1, ADR-25): brain assign adds ` · id:<id>`, brain report takes an id or a number, AS-03 catches a duplicate.
Acceptance: FR-10 to FR-13, NFR-02, NFR-05, NFR-09, NFR-14."""
from __future__ import annotations

import os
import re
import socket
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_brain import BrainTestCase  # noqa: E402

from brain import agent_tools, assistant, checks, cli, config  # noqa: E402

ID = re.compile(r" · id:(t[0-9a-f]{4})(?= |$)")
NA = "10-Action/11-next-actions.md"


class IdCase(BrainTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.add("- [ ] Call the accountant\n- [ ] Draft the report · @office\n- [ ] Book a room\n")

    def add(self, text: str) -> None:
        p = self.vault / NA
        p.write_text(p.read_text(encoding="utf-8") + text, encoding="utf-8")

    def lines(self) -> list[str]:
        return self.read(NA).splitlines()

    def id_of(self, text: str) -> str:
        m = ID.search(next(l for l in self.lines() if text in l))
        self.assertIsNotNone(m, text)
        return m.group(1)


class AssignTest(IdCase):
    def test_assign_adds_id(self):
        code, out = self.run_brain("assign", "accountant", "auto")
        self.assertEqual(code, 0)
        line = next(l for l in self.lines() if "accountant" in l)
        self.assertRegex(line, r"^- \[ \] Call the accountant · @agent:auto · assigned 2026-10-20 · id:t[0-9a-f]{4}$")
        self.assertIn(self.id_of("accountant"), out)

    def test_assign_keeps_existing_id(self):
        self.add("- [ ] Pay the invoice · id:tkeep\n")
        self.run_brain("assign", "invoice", "suggest")
        line = next(l for l in self.lines() if "invoice" in l)
        self.assertEqual(line, "- [ ] Pay the invoice · id:tkeep · @agent:suggest · assigned 2026-10-20")

    def test_unassigned_has_no_id(self):
        self.run_brain("assign", "accountant", "auto")
        self.add("- [ ] Written by hand later\n")
        for line in self.lines():
            if "accountant" not in line:
                self.assertNotRegex(line, r"id:")

    def test_assign_touches_only_that_line(self):
        before = self.lines()
        self.run_brain("assign", "room", "full")
        after = self.lines()
        self.assertEqual(len(before), len(after))
        changed = [i for i, (a, b) in enumerate(zip(before, after)) if a != b]
        self.assertEqual(len(changed), 1)
        self.assertTrue(after[changed[0]].startswith(before[changed[0]]))

    def test_no_new_command_for_ids(self):
        commands = set(cli.build_parser()._subparsers._group_actions[0].choices)
        self.assertFalse({c for c in commands if "id" in re.split(r"[-_]", c) or c in {"new-task", "task"}})

    def test_agent_cannot_assign(self):
        os.environ["BRAIN_ACTOR"] = "agent"
        try:
            code, out = self.run_brain("assign", "accountant", "auto")
        finally:
            os.environ.pop("BRAIN_ACTOR")
        self.assertEqual(code, 1)
        self.assertNotIn("id:", self.read(NA))

    def test_id_unique(self):
        brain = self.brain()
        first = assistant.new_id(brain, "- [ ] Call the accountant", set())
        self.assertNotEqual(assistant.new_id(brain, "- [ ] Call the accountant", {first}), first)
        # the id assign would make is already on another line: assign takes the next one
        self.add(f"- [ ] Something else · id:{first}\n")
        self.run_brain("assign", "accountant", "auto")
        self.assertNotEqual(self.id_of("accountant"), first)
        self.assertEqual([w for w in checks.check(self.brain())[1] if w.startswith("AS-03")], [])

    def test_id_not_digits_only(self):
        for stamp in ("2026-10-20T21:30:00", "2026-10-21T08:00:00", "2026-11-01T00:00:00"):
            os.environ[config.NOW_ENV] = stamp
            for text in ("a", "b", "c", "d"):
                self.assertRegex(assistant.new_id(self.brain(), text, set()), r"^t[0-9a-f]{4}$")
        self.toml_assistant('id_prefix = "9"\n')
        code, out = self.run_brain("assign", "accountant", "auto")
        self.assertEqual(code, 2)
        self.assertIn("must start with a letter", out)
        self.assertNotIn("· assigned 2026", self.read(NA))

    def toml_assistant(self, extra: str) -> None:
        (self.tmp / "brain.toml").write_text(f'[brain]\nversion = "4.5.0"\nvault = "vault"\n[assistant]\n{extra}',
                                             encoding="utf-8")

    def test_id_format_from_config(self):
        self.toml_assistant('id_prefix = "job-"\nid_length = 6\nid_key = "ref"\n')
        self.run_brain("assign", "accountant", "auto")
        line = next(l for l in self.lines() if "accountant" in l)
        self.assertRegex(line, r" · ref:job-[0-9a-f]{6}$")
        ref = re.search(r"ref:(\S+)", line).group(1)
        code, out = self.run_brain("report", ref, "done it")
        self.assertEqual(code, 0, out)

    def test_id_follows_brain_now(self):
        self.run_brain("assign", "accountant", "auto")
        first = self.id_of("accountant")
        self.setUp()
        self.run_brain("assign", "accountant", "auto")
        self.assertEqual(self.id_of("accountant"), first)
        self.setUp()
        os.environ[config.NOW_ENV] = "2026-10-21T09:00:00"
        self.run_brain("assign", "accountant", "auto")
        self.assertNotEqual(self.id_of("accountant"), first)

    def test_assign_opens_no_socket(self):
        def refuse(*a, **k):
            raise AssertionError("opened a socket")

        with mock.patch.object(socket, "socket", refuse):
            self.assertEqual(self.run_brain("assign", "accountant", "auto")[0], 0)
            self.assertEqual(self.run_brain("report", "1", "ok")[0], 0)


class ReportTest(IdCase):
    def setUp(self) -> None:
        super().setUp()
        self.run_brain("assign", "accountant", "auto")
        self.run_brain("assign", "room", "suggest")

    def test_assigned_prints_id(self):
        code, out = self.run_brain("assigned")
        self.assertIn(f"id:{self.id_of('accountant')}", out)
        self.assertIn(f"id:{self.id_of('room')}", out)
        self.assertRegex(out.splitlines()[0], r"^1 · auto · Call the accountant")

    def test_assigned_without_id_prints_as_before(self):
        self.add("- [ ] Old style · @agent:auto · assigned 2026-10-19\n")
        out = self.run_brain("assigned")[1]
        self.assertIn("3 · auto · Old style · @agent:auto · assigned 2026-10-19\n", out)

    def test_report_by_id(self):
        tid = self.id_of("room")
        code, out = self.run_brain("report", tid, "Room booked for Monday")
        self.assertEqual(code, 0, out)
        self.assertIn("Done: Book a room.", out)
        done = [l for l in self.lines() if l.startswith("- [x]")]
        self.assertEqual(len(done), 1)
        self.assertIn(f"id:{tid} · done 2026-10-20", done[0])
        inbox = [l for l in self.read("00-Inbox/Inbox.md").splitlines() if "Result" in l]
        self.assertEqual(inbox, ['- [2026-10-20 21:30] (assistant) Result "Book a room": Room booked for Monday'])

    def test_report_by_number_still_works(self):
        code, out = self.run_brain("report", "1", "Called them")
        self.assertEqual(code, 0, out)
        self.assertEqual(len([l for l in self.lines() if l.startswith("- [x]")]), 1)
        self.assertEqual(len([l for l in self.read("00-Inbox/Inbox.md").splitlines() if "Result" in l]), 1)
        self.assertIn('Result "Call the accountant":', self.read("00-Inbox/Inbox.md"))

    def test_report_id_after_reorder(self):
        tid = self.id_of("room")
        p = self.vault / NA
        lines = p.read_text(encoding="utf-8").splitlines()
        lines.insert(8, "- [ ] A new first thing · @agent:auto · assigned 2026-10-20")   # shifts numbers
        lines.reverse()
        p.write_text("\n".join(lines) + "\n", encoding="utf-8")
        code, out = self.run_brain("report", tid, "booked")
        self.assertEqual(code, 0, out)
        self.assertIn("Done: Book a room.", out)

    def test_report_unknown_id_exit_2(self):
        before = (self.read(NA), self.read("00-Inbox/Inbox.md"))
        code, out = self.run_brain("report", "tnope", "x")
        self.assertEqual(code, 2)
        self.assertIn("No open task with id tnope at this level. Run brain assigned to see the list.", out)
        self.assertEqual((self.read(NA), self.read("00-Inbox/Inbox.md")), before)

    def test_report_id_above_level_is_not_found(self):
        tid = self.id_of("accountant")                      # level auto
        code, out = self.run_brain("report", tid, "x", "--level", "suggest")
        self.assertEqual(code, 2)
        self.assertIn("No open task with id", out)

    def test_report_done_task_by_id_is_not_found(self):
        tid = self.id_of("room")
        self.run_brain("report", tid, "first")
        code, out = self.run_brain("report", tid, "again")
        self.assertEqual(code, 2)

    def test_report_unknown_number_unchanged(self):
        code, out = self.run_brain("report", "9", "x")
        self.assertEqual((code, out), (2, "No task number 9. Run brain assigned to see the list.\n"))

    def test_agent_tool_report_takes_id_or_number(self):
        self.assertEqual(agent_tools._report({"id": "t1a2b", "result": "ok"}), ["report", "t1a2b", "ok"])
        self.assertEqual(agent_tools._report({"number": "2", "result": "ok", "max_level": "auto"}),
                         ["report", "2", "ok", "--level", "auto"])
        self.assertEqual(agent_tools._report({"id": "t1a2b", "number": "2", "result": "ok"})[1], "t1a2b")
        self.assertTrue(agent_tools._report({"result": "ok"}).startswith("ERROR"))
        self.assertTrue(agent_tools._report({"id": "t1"}).startswith("ERROR"))
        schema = agent_tools.BY_NAME["brain_report"]["schema"]
        self.assertIn("id", schema["properties"])
        self.assertEqual(schema["required"], ["result"])

    def test_migrate_dry_run_unchanged_by_ids(self):
        code, out = self.run_brain("migrate", "--dry-run")
        self.assertEqual(code, 0, out)
        self.assertIn("Nothing to migrate: this brain already uses the current names.", out)

    def test_kg_build_ignores_the_id(self):
        code, out = self.run_brain("kg", "build", "--no-llm")
        self.assertEqual(code, 0, out)
        triples = self.read("_kg/triples.jsonl") if (self.vault / "_kg/triples.jsonl").exists() else ""
        self.assertNotIn("id:t", triples)

    def test_plain_text_drops_the_id(self):
        line = next(l for l in self.lines() if "accountant" in l)
        text = line[len("- [ ] "):]
        self.assertEqual(assistant.plain_text(self.brain(), text), "Call the accountant")


class DuplicateAndDashIdTest(IdCase):
    """TM-06 (report refuses when two open tasks share an id) and BUG-01 (an id that starts with -)."""

    def two_with_same_id(self):
        self.add("- [ ] First twin · @agent:auto · assigned 2026-10-20 · id:tsame\n"
                 "- [ ] Second twin · @agent:suggest · assigned 2026-10-20 · id:tsame\n")

    def test_report_duplicate_id_exit_2(self):
        self.two_with_same_id()
        before = (self.read(NA), self.read("00-Inbox/Inbox.md"))
        code, out = self.run_brain("report", "tsame", "done")
        self.assertEqual(code, 2)
        self.assertIn("2 open next actions carry id tsame", out)
        self.assertRegex(out, r"\(lines \d+, \d+\)")
        self.assertEqual((self.read(NA), self.read("00-Inbox/Inbox.md")), before)   # nothing was written

    def test_report_duplicate_id_refused_at_any_level(self):
        self.two_with_same_id()
        code, _ = self.run_brain("report", "tsame", "done", "--level", "suggest")   # only one is at that level
        self.assertEqual(code, 2)

    def test_report_duplicate_id_counts_an_unassigned_line(self):
        self.add("- [ ] Assigned · @agent:auto · assigned 2026-10-20 · id:tdup\n- [ ] Plain copy · id:tdup\n")
        self.assertEqual(self.run_brain("report", "tdup", "x")[0], 2)

    def test_report_done_twin_is_not_a_duplicate(self):
        self.add("- [x] Finished · @agent:auto · assigned 2026-10-19 · id:tdup · done 2026-10-19\n"
                 "- [ ] Open · @agent:auto · assigned 2026-10-20 · id:tdup\n")
        code, out = self.run_brain("report", "tdup", "ok")
        self.assertEqual(code, 0, out)
        self.assertIn("Done: Open.", out)

    def test_report_by_position_still_works_with_duplicates(self):
        self.two_with_same_id()
        self.assertEqual(self.run_brain("report", "1", "ok")[0], 0)

    def test_duplicate_over_mcp_tool_is_an_error(self):
        import shutil
        from test_brain import REPO
        shutil.copytree(REPO / "tools", self.tmp / "tools", ignore=shutil.ignore_patterns("__pycache__"))
        self.two_with_same_id()
        out = agent_tools.call(self.tmp, "brain_report", {"id": "tsame", "result": "x"}, self.tmp)
        self.assertTrue(out.startswith("[exit code 2]"), out)
        self.assertIn("carry id tsame", out)
        self.assertNotIn("[x] First twin", self.read(NA))

    def dash_task(self):
        self.add("- [ ] Dash task · @agent:suggest · assigned 2026-10-20 · id:-abc\n")

    def test_report_id_after_double_dash(self):
        self.dash_task()
        code, out = self.run_brain("report", "--", "-abc", "all done")
        self.assertEqual(code, 0, out)
        self.assertIn("Done: Dash task.", out)
        self.assertIn("id:-abc · done 2026-10-20", self.read(NA))

    def test_report_id_by_option(self):
        self.dash_task()
        code, out = self.run_brain("report", "--id=-abc", "all", "done")
        self.assertEqual(code, 0, out)
        self.assertIn('Result "Dash task": all done', self.read("00-Inbox/Inbox.md"))

    def test_report_id_option_with_one_word_result(self):
        self.add("- [ ] Plain id task · @agent:suggest · assigned 2026-10-20 · id:tabcd\n")
        code, out = self.run_brain("report", "--id", "tabcd", "done")
        self.assertEqual(code, 0, out)

    def test_report_without_a_reference_is_an_error(self):
        code, out = self.run_brain("report", "--level", "suggest", "--id=", "x")
        self.assertEqual(code, 2)

    def test_assigned_lists_the_dash_id_and_it_is_a_valid_id(self):
        self.dash_task()
        self.assertEqual([a.id for a in assistant.assignments(self.brain()) if "Dash" in a.text], ["-abc"])
        self.assertNotIn("AS-03", self.run_brain("check")[1])

    def test_agent_tool_keeps_a_dash_id_an_id(self):
        self.assertEqual(agent_tools._report({"id": "-abc", "result": "ok"}), ["report", "--id=-abc", "ok"])

    def test_dash_id_over_the_tool(self):
        import shutil
        from test_brain import REPO
        shutil.copytree(REPO / "tools", self.tmp / "tools", ignore=shutil.ignore_patterns("__pycache__"))
        self.dash_task()
        out = agent_tools.call(self.tmp, "brain_report", {"id": "-abc", "result": "ok"}, self.tmp)
        self.assertIn("Done: Dash task.", out)


class As03Test(IdCase):
    def warned(self) -> list[str]:
        return [w for w in checks.check(self.brain())[1] if w.startswith("AS-03")]

    def test_duplicate_id(self):
        self.add("- [ ] One · id:t3fa9\n- [x] Two · id:t3fa9 · done 2026-10-01\n")
        w = self.warned()
        self.assertEqual(len(w), 1)
        self.assertRegex(w[0], r"^AS-03 · next action line \d+: id t3fa9 is also on line \d+$")

    def test_digits_only_id(self):
        self.add("- [ ] One · id:123\n")
        self.assertEqual(len(self.warned()), 1)
        self.assertIn("only digits", self.warned()[0])

    def test_unique_ids_ok(self):
        self.add("- [ ] One · id:t3fa9\n- [ ] Two · id:t3fb0\n- [ ] Three · no id\n")
        self.assertEqual(self.warned(), [])

    def test_as03_never_error_and_switch(self):
        self.add("- [ ] One · id:t3fa9\n- [ ] Two · id:t3fa9\n")
        self.assertEqual(checks.check(self.brain())[0], [])
        (self.tmp / "brain.toml").write_text('[brain]\nversion = "4.5.0"\nvault = "vault"\n[checks]\ntask_ids = false\n',
                                             encoding="utf-8")
        self.assertEqual(self.warned(), [])

    def test_id_stable_after_edits(self):
        self.run_brain("assign", "accountant", "auto")
        tid = self.id_of("accountant")
        p = self.vault / NA
        p.write_text(p.read_text(encoding="utf-8").replace("- [ ] Book a room\n", "") + "- [ ] New\n", encoding="utf-8")
        self.run_brain("assign", "Draft", "auto")
        self.run_brain("report", "1", "done")
        self.assertIn(f"id:{tid}", self.read(NA))
        self.assertEqual(self.id_of("Draft") != tid, True)


if __name__ == "__main__":
    unittest.main()
