import re
import unittest
from pathlib import Path

CSS = (Path(__file__).resolve().parents[3] / "static/css/style.css").read_text(encoding="utf-8")
RULES = [(" ".join(s.split()), b) for s, b in re.findall(r"([^{}]+)\{([^{}]*)\}", re.sub(r"/\*.*?\*/", "", CSS, flags=re.S))]


class HomeHoverTests(unittest.TestCase):
    def test_no_home_hover_uses_the_blue_circle_or_a_white_outline(self):
        for selector, body in RULES:
            if "dashboard-home" in selector and re.search(r":hover(?!\))", selector.replace(":not(:hover)", "")):
                self.assertNotIn("#1295b5", body, selector)
                self.assertNotIn("border-color: #fff", body, selector)

    def test_scenes_security_and_title_circles_share_the_one_hover(self):
        shared = next(s for s, b in RULES if ".dashboard-home-docs-tile:is(:hover" in s and "--tapo-card-menu-hover-bg" in b)
        self.assertIn(":is(.dashboard-home-light-btn, .dashboard-home-arm-btn).settings-item:is(:hover, :focus-visible)", shared)
        circle = next(b for s, b in RULES if "button.dashboard-home-card-search-btn):is(:hover" in s)
        self.assertIn("--ui-icon-circle-bg: var(--tapo-card-menu-hover-bg);", circle)
        self.assertIn("--ui-icon-circle-border-color: var(--tapo-card-menu-hover-border);", circle)
