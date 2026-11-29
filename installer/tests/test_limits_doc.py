"""The shape of the ledger docs/limits.md (the T06a plan's 4.10 and 4.11; D94): its tables have the
six columns, no pipe inside a cell, and every row a value, a source and a trial or "not tried".
Form only, never content (D21)."""

from __future__ import annotations

import unittest

from tests.test_docs_shape import DOCS, EM_DASH, cells, tables

LIMITS = DOCS / "limits.md"
HEADER = ["Limit", "Value", "Where set", "Source", "What a user meets", "Trial"]


class LimitsShapeTest(unittest.TestCase):
    def setUp(self) -> None:
        self.text = LIMITS.read_text(encoding="utf-8")

    def test_every_table_has_the_six_columns(self) -> None:
        found = tables(self.text, HEADER)
        self.assertGreater(len(found), 0)
        table_lines = [x for x in self.text.split("\n") if x.startswith("|")]
        headers = [x for x in table_lines if cells(x) == HEADER]
        self.assertEqual(len(headers), len(found))
        for line in table_lines:  # a pipe inside a cell would change the count
            self.assertEqual(len(cells(line)), len(HEADER), line[:80])

    def test_every_row_names_a_value_a_source_and_a_trial(self) -> None:
        rows = [row for table in tables(self.text, HEADER) for row in table]
        self.assertGreater(len(rows), 0)
        for row in rows:
            for name, cell in zip(HEADER, row, strict=True):
                self.assertTrue(cell, f"{row[0]}: {name} is empty")

    def test_no_em_dash(self) -> None:
        self.assertNotIn(EM_DASH, self.text)


if __name__ == "__main__":
    unittest.main()
