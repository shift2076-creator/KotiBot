import re
import unittest
from pathlib import Path

CSS = (Path(__file__).resolve().parents[3] / "static/css/style.css").read_text(encoding="utf-8")


def body(selector):
    return re.findall(re.escape(selector) + r" \{([^{}]*)\}", CSS)[-1]


class HomeSubduedControlsTests(unittest.TestCase):
    def test_one_subdued_colour_follows_the_theme(self):
        self.assertIn("--subdued-control: color-mix(in srgb, color-mix(in srgb, var(--text) 62%, var(--dashboard-aside-bg)) 82%, var(--teal-3));", body(".dashboard-home"))

    def test_card_menu_card_search_and_chevrons_use_it(self):
        self.assertIn("--ui-icon-circle-color: var(--subdued-control);", body(".dashboard-home .dashboard-home-nowplaying-brand.dashboard-home-card-search-btn"))
        self.assertIn("color: var(--subdued-control);", body(".dashboard-home .dashboard-home-pager"))

    def test_the_web_search_magnifier_is_not_one_of_them(self):
        self.assertNotIn("dashboard-home-search-section", body(".dashboard-home .dashboard-home-nowplaying-brand.dashboard-home-card-search-btn"))


if __name__ == "__main__":
    unittest.main()
