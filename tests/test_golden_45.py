"""Golden output of 4.5.0 (FR-12, NFR-10): with a Next Actions file that has no ids, check, assign, assigned,
report <n>, weekly and kg build print what 4.5.0 printed. The fixtures in tests/fixtures/golden-4.5/ were captured from the
4.5.0 release commit (f606799) before the M1 code changed, on the template vault only."""
from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_brain import BrainTestCase  # noqa: E402

GOLDEN = Path(__file__).resolve().parent / "fixtures" / "golden-4.5"
ID_SEGMENT = re.compile(r" · id:t[0-9a-f]{4}")   # the one thing 4.6.0 adds: brain assign puts an id on the line it assigns
TASKS = ("- [ ] Call the accountant · @home · ~15'\n- [ ] Draft the quarterly report\n"
         "- [ ] Book a meeting room · @office\n")


def scenario(case: BrainTestCase) -> dict[str, str]:
    """Run the commands in a fixed order on the template vault at a fixed time; return name -> text."""
    na = case.vault / "10-Action/11-next-actions.md"
    na.write_text(na.read_text(encoding="utf-8") + TASKS, encoding="utf-8")
    out: dict[str, str] = {}

    def run(name: str, *args: str) -> None:
        code, text = case.run_brain(*args)
        out[name] = f"exit {code}\n{text}"

    run("check", "check")
    run("assign", "assign", "accountant", "auto")
    out["next-actions-after-assign"] = na.read_text(encoding="utf-8")
    run("assigned", "assigned")
    run("assigned-level", "assigned", "--level", "suggest")
    run("report", "report", "1", "Called", "them;", "the", "invoice", "is", "due", "Friday")
    out["next-actions-after-report"] = na.read_text(encoding="utf-8")
    out["inbox-after-report"] = (case.vault / "00-Inbox/Inbox.md").read_text(encoding="utf-8")
    run("report-no-such-number", "report", "7", "nothing")
    run("weekly", "weekly")
    run("kg-build", "kg", "build", "--no-llm")
    return out


class GoldenTest(BrainTestCase):
    def test_outputs_equal_4_5_0(self):
        """Every output equals 4.5.0's once the id segment of the assigned line is taken out."""
        got = scenario(self)
        for name, text in got.items():
            with self.subTest(name):
                want = (GOLDEN / f"{name}.txt").read_text(encoding="utf-8")
                self.assertEqual(ID_SEGMENT.sub("", text), want)

    def test_only_the_assigned_line_gained_an_id(self):
        got = scenario(self)
        self.assertEqual(len(ID_SEGMENT.findall(got["next-actions-after-assign"])), 1)
        self.assertEqual(len(ID_SEGMENT.findall(got["next-actions-after-report"])), 1)
        self.assertEqual(len(ID_SEGMENT.findall(got["inbox-after-report"])), 0)

    def test_fixtures_have_no_extra_files(self):
        got = scenario(self)
        self.assertEqual({p.stem for p in GOLDEN.glob("*.txt")}, set(got))


if __name__ == "__main__":
    unittest.main()
