"""Hover picks an object up: it rises and casts the deeper shadow (owner, 2026-12-30)."""
import re
import unittest
from pathlib import Path

CSS = (Path(__file__).resolve().parents[3] / "static/css/style.css").read_text(encoding="utf-8")
LIFT = CSS[CSS.index("/* Every link and link-like control"):CSS.index("/* A Feed story lifts as one")]


class OneHoverTests(unittest.TestCase):
    def test_every_card_object_is_on_the_one_list(self):
        for selector in ("labelled", "hive:not(.is-blank)", "docs-tile", "jukebox-item", "light-btn", "pager", "section-pick"):
            self.assertEqual(LIFT.count(".dashboard-home-" + selector + ",\n"), 4, selector)

    def test_a_box_or_house_moves_as_one(self):
        self.assertIn(":is(.dashboard-home-labelled, .dashboard-home-hive, .dashboard-home-hive-tile) > * {\n  translate: none !important;", LIFT)

    def test_an_object_is_drawn_the_same_at_rest_and_raised(self):
        self.assertIn("will-change: translate;", LIFT)

    def test_the_lift_changes_only_position_and_shadow(self):
        properties = set(re.findall(r"^\s+([a-z-]+): [^{}\n]*;", re.sub(r"/\*.*?\*/", "", LIFT, flags=re.S), flags=re.M))
        self.assertEqual(properties, {"transition", "will-change", "position", "translate", "top", "filter", "z-index"})


if __name__ == "__main__":
    unittest.main()
