"""Active states keep their own colours: a dulling pass never touches them (owner, 2026-12-27)."""

import pathlib
import unittest

CSS = pathlib.Path(__file__).resolve().parents[3] / "static/css"


class ActiveColourTests(unittest.TestCase):
    def test_active_fills_are_not_dulled(self):
        self.assertIn("--btn-normal: #DFFDFD;", (CSS / "theme-light.css").read_text(encoding="utf-8"))
        style = (CSS / "style.css").read_text(encoding="utf-8")
        start = style.index(".movies-filters .dashboard-activity-filter.active {")
        self.assertIn("background: var(--primary-5);", style[start:style.index("}", start)])


if __name__ == "__main__":
    unittest.main()
