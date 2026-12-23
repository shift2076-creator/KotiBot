import re
import unittest
from pathlib import Path

CSS = (Path(__file__).resolve().parents[3] / "static/css/style.css").read_text(encoding="utf-8")
RULES = [(" ".join(s.split()), b) for s, b in re.findall(r"([^{}]+)\{([^{}]*)\}", re.sub(r"/\*.*?\*/", "", CSS, flags=re.S))]
BAR = ".dashboard-home-movies .movies-filters"


def rule(selector):
    return next(body for name, body in RULES if name == selector)


class TheaterFilterTests(unittest.TestCase):
    def test_the_filter_row_is_a_card_colour_band_with_the_standard_gap(self):
        body = rule(BAR)
        self.assertIn("background: var(--dashboard-aside-bg);", body)
        self.assertIn("gap: var(--inner-space);", body)

    def test_a_chosen_filter_is_a_chip_in_the_hover_colour_not_green_text(self):
        body = rule(BAR + " .dashboard-activity-filter.active")
        self.assertIn("background: var(--tapo-card-menu-hover-bg);", body)
        self.assertIn("color: var(--text);", body)
        self.assertNotIn("crumb", body)


if __name__ == "__main__":
    unittest.main()
