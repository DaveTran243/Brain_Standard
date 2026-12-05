"""Repository checks that run on every platform (NFR-03, FR-14, FR-17; DAB ADR-29).

- the word of the removed platform appears only in the files and the two parts of the DAB that are history;
- the removed plugin and its test are gone, and docs/migration.md does not point at the removed folder;
- tools/brain/, bin/ and integrations/ import only the standard library.
"""
from __future__ import annotations

import ast
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORD = "jav" + "is"                       # spelled in two pieces so this file does not hold the word
SKIP_DIRS = {".git", ".brain", "__pycache__", "node_modules"}
HISTORY_FILES = {"CHANGELOG.md", "tools/brain/migrate.py", "tests/test_migrate.py",
                 "docs/glossary.md", "docs/migration.md"}
HISTORY_DIRS = ("archive/", "tests/fixtures/brain-3.0/")
ARCHITECTURE = "docs/architecture.md"
# (first heading, heading where the range stops): the range is history
ARCH_RANGES = (("### 0.4", "## 1."), ("### ADR-10", "### ADR-13"))


def rel(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def text_files():
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file() or SKIP_DIRS & set(path.relative_to(ROOT).parts):
            continue
        try:
            yield path, path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue                       # binary


def architecture_history_lines(lines: list[str]) -> set[int]:
    """Line numbers (0-based) inside the history ranges, found by heading, not by number."""
    inside: set[int] = set()
    for start, stop in ARCH_RANGES:
        first = next(i for i, line in enumerate(lines) if line.startswith(start))
        last = next(i for i in range(first + 1, len(lines)) if lines[i].startswith(stop))
        inside.update(range(first, last))
    return inside


class RemovedPlatformTest(unittest.TestCase):
    def test_word_only_in_history(self):
        found = []
        for path, text in text_files():
            name = rel(path)
            if name in HISTORY_FILES or name.startswith(HISTORY_DIRS):
                continue
            lines = text.split("\n")
            skip = architecture_history_lines(lines) if name == ARCHITECTURE else set()
            found += [f"{name}:{n + 1}" for n, line in enumerate(lines)
                      if n not in skip and WORD in line.lower()]
        self.assertEqual(found, [], "the removed platform is named outside the history files")

    def test_architecture_ranges_exist(self):
        lines = (ROOT / ARCHITECTURE).read_text(encoding="utf-8").split("\n")
        self.assertTrue(architecture_history_lines(lines))

    def test_removed_paths_are_gone(self):
        self.assertFalse((ROOT / "integrations" / WORD).exists())
        self.assertFalse((ROOT / "tests" / f"test_{WORD}_plugin.py").exists())

    def test_migration_does_not_point_at_removed_folder(self):
        text = (ROOT / "docs/migration.md").read_text(encoding="utf-8")
        self.assertNotIn(f"integrations/{WORD}", text.lower())
        for target in re.findall(r"\]\((\.\./[^)#]+)", text):
            self.assertTrue((ROOT / "docs" / target).resolve().exists(), target)


class StandardLibraryOnlyTest(unittest.TestCase):
    def modules(self, folder: Path):
        for path in sorted(folder.rglob("*.py")):
            if "__pycache__" in path.parts:
                continue
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"), str(path))):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        yield path, alias.name.split(".")[0]
                elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                    yield path, node.module.split(".")[0]

    def test_imports_are_standard_library_or_the_brain_package(self):
        own = {"brain"}
        bad = []
        for folder in ("tools/brain", "bin", "integrations"):
            for path, mod in self.modules(ROOT / folder):
                if mod not in sys.stdlib_module_names and mod not in own:
                    # a sibling module of the same folder (for example write_guard next to its tests)
                    if not (path.parent / f"{mod}.py").exists():
                        bad.append(f"{rel(path)}: {mod}")
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
