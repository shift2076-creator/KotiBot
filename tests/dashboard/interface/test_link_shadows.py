"""One shadow on every link at rest, one deeper shadow when it is picked up (owner, 2026-12-30)."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3] / "static/css"
CSS = (ROOT / "style.css").read_text(encoding="utf-8")
THEMES = ("theme-dark.css", "theme-light.css", "themes/black.css", "themes/subdued.css")
LIFT = CSS[CSS.index("/* Every link and link-like control"):CSS.index("/* A Feed story lifts as one")]


class LinkShadowTests(unittest.TestCase):
    def test_each_theme_sets_the_two_shadows_and_no_other_link_token(self):
        for name in THEMES:
            text = (ROOT / name).read_text(encoding="utf-8")
            self.assertEqual(sorted(re.findall(r"--link-[a-z-]+(?=:)", text)), ["--link-lift-shadow", "--link-shadow"], name)

    def test_black_glows_white(self):
        text = (ROOT / "themes/black.css").read_text(encoding="utf-8")
        self.assertRegex(text, r"--link-shadow: drop-shadow\([^;]*rgba\(255, 255, 255")

    def test_links_rest_and_lift_on_the_one_list(self):
        self.assertEqual(LIFT.count("  filter: var(--link-shadow);"), 1)
        self.assertIn(":where(\n  a[href],", LIFT)
        self.assertEqual(LIFT.count("filter: var(--link-lift-shadow);"), 4)

    def test_nothing_else_sets_a_link_shadow_token_by_another_name(self):
        for name in ("style.css", "modals.css"):
            used = set(re.findall(r"var\((--link-[a-z-]+)\)", (ROOT / name).read_text(encoding="utf-8")))
            self.assertLessEqual(used, {"--link-shadow", "--link-lift-shadow"}, name)

    def test_a_house_and_a_story_add_no_shadow_inside(self):
        self.assertNotIn("drop-shadow(", CSS[CSS.index("\n.dashboard-home-rows.is-beehive {"):][:200])
        self.assertIn(".dashboard-home-hive:not(.is-blank),", LIFT)
        self.assertIn(".dashboard-home .dashboard-home-news-hit * {\n  text-shadow: none;", CSS)

    def test_a_feed_story_and_a_picker_lift_as_one(self):
        self.assertIn(".dashboard-home-news-row:hover > a.dashboard-home-news-hit", CSS)
        self.assertIn(".smart-home-pick:hover > .smart-home-pick-box,", CSS)


if __name__ == "__main__":
    unittest.main()
