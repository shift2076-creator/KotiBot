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

    def test_scenes_and_security_buttons_light_up_per_button_not_in_a_box(self):
        shared = next(s for s, b in RULES if ".dashboard-home-docs-tile:is(:hover" in s and "--tapo-card-menu-hover-bg" in b)
        self.assertNotIn(".dashboard-home-arm-btn", shared)
        circle = next(b for s, b in RULES if s.endswith(".dashboard-home-mode-circle") and ":is(:hover, :focus-visible) .dashboard-home-mode-circle" in s and "dashboard-home-pair" in s)
        self.assertIn("--ui-icon-circle-bg: var(--dashboard-home-mode-circle-bg);", circle)
        self.assertIn("--ui-icon-circle-color: var(--dashboard-home-mode-icon-active);", circle)

    def test_title_circles_share_the_one_hover(self):
        circle = next(b for s, b in RULES if s == ".ui-icon-circle.card-tool:is(:hover, :focus-visible)")
        self.assertIn("--ui-icon-circle-bg: var(--tapo-card-menu-hover-bg);", circle)
        self.assertIn("--ui-icon-circle-border-color: var(--tapo-card-menu-hover-border);", circle)

    def test_card_header_buttons_have_no_hover_circle(self):
        body = next(b for s, b in RULES if s.endswith(":is(.dashboard-home-nowplaying-head, .dashboard-home-environment-head) > .card-tool"))
        for line in ("--ui-icon-circle-bg: transparent;", "--ui-icon-circle-color: #fff;", "--ui-icon-circle-border-color: transparent;"):
            self.assertIn(line, body)

    def test_play_read_and_resume_are_red_with_a_white_icon(self):
        body = next(b for s, b in RULES if s.endswith(".dashboard-home-light-btn.is-primary .dashboard-home-mode-circle"))
        self.assertIn("--ui-icon-circle-bg: var(--red-5);", body)
        self.assertIn("--ui-icon-circle-color: #fff;", body)

    def test_media_buttons_keep_room_inside_their_hover_box(self):
        body = next(b for s, b in RULES if s == ".dashboard-home .dashboard-home-nowplaying-controls .dashboard-home-light-btn.settings-item")
        self.assertIn("padding-block: var(--inner-space);", body)

    def test_theater_has_more_room_below_the_overview(self):
        meta = next(b for s, b in RULES if s.endswith("[data-home-media-shelf] .dashboard-home-nowplaying-meta"))
        self.assertIn("margin-block: calc(var(--inner-space) * 2) var(--inner-space);", meta)

    def test_header_buttons_show_the_normal_circle_with_the_home_hover_look(self):
        hover = next(b for s, b in RULES if s == ".dashboard-header-nav .smart-home-filter-btn:is(:hover, :focus-visible) .smart-home-filter-circle")
        self.assertIn("background: var(--tapo-card-menu-hover-bg);", hover)
        self.assertIn("border-color: var(--tapo-card-menu-hover-border);", hover)
        nav = next(b for s, b in RULES if s == ".dashboard-header-nav")
        self.assertIn("align-self: center;", nav)

