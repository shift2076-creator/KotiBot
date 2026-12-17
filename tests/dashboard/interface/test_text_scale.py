import re
import unittest
from pathlib import Path

CSS = (Path(__file__).resolve().parents[3] / "static/css/style.css").read_text()


class TextScaleTests(unittest.TestCase):
    def test_each_text_size_sets_its_scale(self):
        for size, scale in (("small", ".8333"), ("large", "1.1667"), ("accessible", "1.3333")):
            self.assertIn(f':root:has(body[data-dashboard-text-size="{size}"]) {{ --text-scale: {scale}; }}', CSS)

    def test_icons_buttons_and_thumbnails_follow_the_scale(self):
        for token in ("--control-size: calc(2.75rem * var(--text-scale));", "--icon-size: calc(var(--inner-space) * 2 * var(--text-scale));",
                      "--news-favicon-size: calc(2rem * var(--text-scale));", "--dashboard-home-cover-height: calc(9.5rem * var(--text-scale));"):
            self.assertIn(token, CSS)

    def test_spacing_and_watermarks_do_not_follow_the_scale(self):
        self.assertNotRegex(CSS, r"--(?:outer-|inner-)?space:[^;]*text-scale")
        mark = CSS[CSS.index(".dashboard-home-watermark {"):].split("}")[0]
        self.assertNotIn("text-scale", mark)


if __name__ == "__main__":
    unittest.main()
