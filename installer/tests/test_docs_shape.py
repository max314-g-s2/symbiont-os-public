"""The shape of the method documents: what a thread or a session relies on when it reads them.

These tests check form, never content (D21). They exist because a pipe inside a table cell once
split a row of a reference file, and because a status file that is appended to stops being read.
Adapted from Max's project template kit v1.0 (tests/test_docs_shape.py) to this repository, where
the tests live under installer/tests/ and the documents under docs/ at the repository root.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

DOCS = Path(__file__).resolve().parents[2] / "docs"

TAGS = {"[measured]", "[literature]", "[assumed]", "[traced]", "[stub]", "[hypothetical]"}
STATUSES = {"ready", "blocked", "in_progress", "review", "done"}
STATUS_HEADINGS = [
    "## 1. Where things stand",
    "## 2. Next step",
    "## 3. Blockers",
    "## 4. Inputs owed",
    "## 5. Green tests",
    "## 6. Timeline map",
]
STATUS_MAX_LINES = 200
TASK_HEADER = ["id", "title", "module", "depends_on", "inputs", "acceptance", "stop_if", "status"]
UNESCAPED_PIPE = re.compile(r"(?<!\\)\|")
EM_DASH = "\u2014"  # the em-dash, written as an escape so this file carries none
METHOD_DOCS = (
    "STATUS.md",
    "TASKS.md",
    "decision_log.md",
    "reference.md",
    "spec.md",
    "qc_checklist.md",
)


def cells(line: str) -> list[str]:
    """Cells of one Markdown table row; a pipe counts unless it is escaped."""
    parts = UNESCAPED_PIPE.split(line.strip())
    return [part.strip() for part in parts[1:-1]]


def tables(text: str, header: list[str]) -> list[list[list[str]]]:
    """Every table of the text whose header row equals `header`, as lists of data rows."""
    found = []
    lines = text.split("\n")
    index = 0
    while index < len(lines):
        line = lines[index]
        if line.startswith("|") and cells(line) == header:
            rows = []
            index += 2  # the header and the separator
            while index < len(lines) and lines[index].startswith("|"):
                rows.append(cells(lines[index]))
                index += 1
            found.append(rows)
        else:
            index += 1
    return found


def read(name: str) -> str:
    return (DOCS / name).read_text(encoding="utf-8")


class StatusShapeTest(unittest.TestCase):
    def test_status_has_its_headings_in_order_and_stays_short(self) -> None:
        lines = read("STATUS.md").split("\n")
        self.assertTrue(lines[0].startswith("# STATUS"))
        self.assertTrue(
            any(line.startswith("Updated ") for line in lines[:4]),
            "the second paragraph starts with 'Updated <date>'",
        )
        positions = []
        for heading in STATUS_HEADINGS:
            hits = [number for number, line in enumerate(lines) if line.startswith(heading)]
            self.assertEqual(len(hits), 1, f"STATUS.md needs exactly one heading {heading!r}")
            positions.append(hits[0])
        self.assertEqual(positions, sorted(positions), "the headings of STATUS.md are out of order")
        self.assertLessEqual(
            len(lines),
            STATUS_MAX_LINES,
            f"STATUS.md has {len(lines)} lines; it is rewritten, not appended, and stays under "
            f"{STATUS_MAX_LINES}. History belongs to the decision log.",
        )


class TaskBoardShapeTest(unittest.TestCase):
    def test_task_rows_are_whole_and_consistent(self) -> None:
        header = TASK_HEADER
        found = tables(read("TASKS.md"), header)
        self.assertEqual(len(found), 1, "TASKS.md has exactly one task table")
        rows = found[0]
        self.assertTrue(rows, "the task table has at least one row")
        ids = [row[0] for row in rows]
        for row in rows:
            self.assertEqual(
                len(row),
                len(header),
                f"task {row[0]!r}: {len(row)} cells, expected {len(header)} (an unescaped pipe?)",
            )
            self.assertTrue(all(cell for cell in row), f"task {row[0]!r}: an empty cell")
            status = row[7].split()[0].rstrip(",;")
            self.assertIn(status, STATUSES, f"task {row[0]!r}: status {row[7]!r}")
        self.assertEqual(len(ids), len(set(ids)), "task ids are unique")
        for row in rows:
            for needed in re.split(r"[,\s]+", row[3]):
                if needed and needed != "none" and re.fullmatch(r"[A-Z]+[0-9]+[a-z]?", needed):
                    self.assertIn(needed, ids, f"task {row[0]!r} depends on {needed!r}")


class ReferenceShapeTest(unittest.TestCase):
    def test_reference_rows_are_whole_tagged_and_located(self) -> None:
        header = ["Key", "Quantity", "Value", "Status", "Locator", "Note"]
        found = tables(read("reference.md"), header)
        self.assertTrue(found, "reference.md has at least one table")
        keys = []
        for rows in found:
            for row in rows:
                self.assertEqual(
                    len(row),
                    len(header),
                    f"reference row {row[0]!r}: {len(row)} cells (an unescaped pipe?)",
                )
                key, _, value, status, locator, note = row
                self.assertRegex(key, r"^[a-z0-9_]+$", f"reference key {key!r}")
                tags = [tag.strip() for tag in status.split("/")]
                self.assertTrue(
                    tags and all(tag in TAGS for tag in tags),
                    f"reference row {key!r}: status {status!r}",
                )
                if "[stub]" in tags:
                    self.assertTrue(note, f"reference row {key!r}: a stub names who supplies it")
                else:
                    self.assertTrue(value, f"reference row {key!r}: a value")
                    self.assertTrue(locator, f"reference row {key!r}: a value without a locator")
                keys.append(key)
        self.assertEqual(len(keys), len(set(keys)), "reference keys are unique")


class DecisionLogShapeTest(unittest.TestCase):
    def test_decision_numbers_and_ledgers(self) -> None:
        text = read("decision_log.md")
        numbers = re.findall(r"^- (D[0-9]+[a-z]?)\. ", text, flags=re.MULTILINE)
        self.assertTrue(numbers, "the decision log holds at least one decision")
        self.assertEqual(len(numbers), len(set(numbers)), "a decision number is defined once")
        questions = tables(text, ["id", "question", "owner", "needed by", "status"])
        self.assertEqual(len(questions), 1, "exactly one open-questions table")
        for row in questions[0]:
            self.assertEqual(len(row), 5, f"open question row {row!r}")
            self.assertRegex(row[0], r"^O[0-9]+$", f"open question row {row!r}")
        concerns = tables(text, ["id", "concern", "answered by", "status"])
        self.assertEqual(len(concerns), 1, "exactly one concerns table")
        for row in concerns[0]:
            self.assertEqual(len(row), 4, f"concern row {row!r}")
            self.assertRegex(row[0], r"^C[0-9]+$", f"concern row {row!r}")


class ConventionsTest(unittest.TestCase):
    def test_method_documents_use_no_em_dash(self) -> None:
        # spec.md §11: documents in docs/ use no em-dashes.
        offenders = [name for name in METHOD_DOCS if EM_DASH in read(name)]
        self.assertEqual(offenders, [], f"em-dash found in {offenders}")

    def test_handoff_and_expectations_come_in_pairs(self) -> None:
        folder = DOCS / "handoffs"
        handoffs = {p.name.removeprefix("handoff_") for p in folder.glob("handoff_*.md")}
        expectations = {
            p.name.removeprefix("expectations_") for p in folder.glob("expectations_*.md")
        }
        self.assertEqual(handoffs, expectations, "every handoff has its expectations file")


if __name__ == "__main__":
    unittest.main()
