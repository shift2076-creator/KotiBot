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

    def test_theater_filter_row_matches_the_theater_card_header(self):
        css = (Path(__file__).resolve().parents[3] / "static/css/style.css").read_text(encoding="utf-8")
        head = re.search(r"\[data-home-media-shelf\] \{ --home-head-bg: (#[0-9a-f]{6}); \}", css).group(1)
        self.assertIn('body[data-shelf-page="theater"] .dashboard-home-shelf .shelf-bar {\n  background: %s;' % head, css)


if __name__ == "__main__":
    unittest.main()
