import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3] / "static/css"
CSS = (ROOT / "style.css").read_text(encoding="utf-8")


class LinkShadowTests(unittest.TestCase):
    def test_every_theme_base_sets_both_tokens(self):
        for name in ("theme-dark.css", "theme-light.css"):
            text = (ROOT / name).read_text(encoding="utf-8")
            self.assertIn("--link-text-shadow:", text, name)
            self.assertIn("--link-box-shadow:", text, name)

    def test_black_glows_white(self):
        text = (ROOT / "themes/black.css").read_text(encoding="utf-8")
        self.assertRegex(text, r"--link-text-shadow: [^;]*rgba\(255, 255, 255")
        self.assertRegex(text, r"--link-box-shadow: [^;]*rgba\(255, 255, 255")

    def test_text_links_and_circles_use_the_tokens(self):
        self.assertRegex(CSS, r"a:where\(:not\(\[class\]\)\),\s*\.dashboard-header-crumb \{\s*text-shadow: var\(--link-text-shadow\);")
        self.assertIn("--ui-icon-circle-shadow: var(--link-box-shadow);", CSS)
        self.assertIn("var(--ui-icon-circle-shadow, 0 0 #0000)", CSS)

    def test_hover_and_focus_deepen_the_shadow(self):
        self.assertIn(".dashboard-header-crumb:is(:hover, :focus-visible) {\n  text-shadow: var(--link-lift-text-shadow);", CSS)
        self.assertIn("--ui-icon-circle-shadow: var(--link-lift-box-shadow);", CSS)
        for name in ("theme-dark.css", "theme-light.css", "themes/black.css", "themes/subdued.css"):
            text = (ROOT / name).read_text(encoding="utf-8")
            for token in ("text-shadow", "box-shadow", "text-filter", "box-filter"):
                self.assertIn("--link-lift-%s:" % token, text, name)

    def test_a_feed_story_lifts_as_one(self):
        # Hover is read on the element that stays still, so the lifted one cannot slip from under the pointer.
        self.assertIn(".dashboard-home-news-row:hover > a.dashboard-home-news-hit", CSS)
        self.assertNotIn(".dashboard-home-news-title:is(:hover", CSS)

    def test_a_picker_lifts_as_one(self):
        self.assertIn(".smart-home-pick:hover > .smart-home-pick-box {\n    translate: 0 -.25rem;", CSS)

    def test_covers_text_links_and_bare_glyphs_are_covered(self):
        self.assertRegex(CSS, r"\.dashboard-home-album-photo,\s*\.dashboard-home-library-cover,\s*\.dashboard-home-jukebox-cover \{\s*box-shadow: var\(--link-box-shadow\);")
        self.assertIn("filter: var(--link-text-filter);", CSS)
        self.assertIn("filter: var(--link-box-filter);", CSS)
        for name in ("theme-dark.css", "theme-light.css", "themes/black.css", "themes/subdued.css"):
            text = (ROOT / name).read_text(encoding="utf-8")
            self.assertIn("--link-text-filter: drop-shadow(", text, name)
            self.assertIn("--link-box-filter: drop-shadow(", text, name)

    def test_shelf_filter_buttons_cast_and_lift(self):
        css = (Path(__file__).resolve().parents[3] / "static/css/style.css").read_text(encoding="utf-8")
        bar = ".dashboard-home-shelf .shelf-bar .dashboard-activity-filter"
        self.assertIn(bar + " {\n  filter: var(--link-text-filter);", css)
        self.assertIn(bar + ":focus-visible {\n  translate: 0 -.25rem;\n  filter: var(--link-lift-text-filter);", css)


if __name__ == "__main__":
    unittest.main()
