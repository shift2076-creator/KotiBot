"""One button width on the page, set by the templates; cards set only heights (owner, 2026-12-27)."""

import pathlib
import re
import unittest

CSS = (pathlib.Path(__file__).resolve().parents[3] / "static/css/style.css").read_text(encoding="utf-8")


class ButtonWidthTests(unittest.TestCase):
    def test_every_cell_is_sized_by_the_one_token(self):
        self.assertIn(".dashboard-home-environment-gauge) {\n  inline-size: var(--cell-width);", CSS)
        self.assertIn("    inline-size: var(--cell-width);\n    block-size: calc(6.625rem", CSS)
        self.assertIn("--docs-tile-width: var(--cell-width);", CSS)
        self.assertEqual(3, len(re.findall(r"inline-size: min\(var\(--cell-width\), ", CSS)))


if __name__ == "__main__":
    unittest.main()
