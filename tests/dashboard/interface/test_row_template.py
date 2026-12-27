"""Row template: standard gap between objects, slack in the padding around them (owner, 2026-12-27)."""

import pathlib
import unittest

CSS = (pathlib.Path(__file__).resolve().parents[3] / "static/css/style.css").read_text(encoding="utf-8")


def rule(selector):
    start = CSS.index("\n" + selector + " {")
    return CSS[start:CSS.index("}", start)]


class RowTemplateTests(unittest.TestCase):
    def test_rows_never_spread_their_slack_between_objects(self):
        for selector in (".dashboard-home-row", ".dashboard-home-row-grid",
                         ".dashboard-home-pair :is(.dashboard-home-arm-row, .dashboard-home-light-row)"):
            box = rule(selector)
            self.assertIn("justify-content: center;", box, selector)
            self.assertIn("gap: var(--inner-space);", box, selector)
        self.assertNotIn("gap:", rule(".dashboard-home-row.is-short"))


if __name__ == "__main__":
    unittest.main()
