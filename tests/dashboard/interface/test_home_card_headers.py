"""Home cards have no icon beside their title (owner, 2026-12-27)."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


class HomeCardHeaderTests(unittest.TestCase):
    def test_no_home_card_asks_for_a_header_icon(self):
        calls = []

        for path in sorted((ROOT / "static/js").glob("dashboard-*.js")):
            if path.name == "dashboard-card-header.js":
                continue

            calls += re.findall(r"dashboardCardHeader(?:Html)?\(\{[^}]*\}", path.read_text(encoding="utf-8"))

        self.assertEqual(len(calls), 10)

        for call in calls:
            self.assertNotRegex(call, r"\bicon:")

    def test_theater_progress_fills_take_the_play_button_red(self):
        css = (Path(__file__).resolve().parents[3] / "static/css/style.css").read_text(encoding="utf-8")
        self.assertIn('body[data-shelf-page="theater"] .dashboard-home-shelf :is(.shelf-cover-flow, .shelf-cover-progress, .dashboard-home-nowplaying-track)'
                      ' > span {\n  background: var(--red-5);', css)

    def test_shelf_filters_are_as_tall_as_the_circle_button(self):
        css = (Path(__file__).resolve().parents[3] / "static/css/style.css").read_text(encoding="utf-8")
        rule = re.search(r"\n\.dashboard-home-shelf \.shelf-bar \.dashboard-activity-filter \{\n  /\*[^}]*\}", css).group(0)
        self.assertIn("min-block-size: var(--control-size);", rule)


if __name__ == "__main__":
    unittest.main()
