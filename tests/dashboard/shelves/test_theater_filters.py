import re
import unittest
from pathlib import Path

CSS = (Path(__file__).resolve().parents[3] / "static/css/style.css").read_text(encoding="utf-8")
RULES = [(" ".join(s.split()), b) for s, b in re.findall(r"([^{}]+)\{([^{}]*)\}", re.sub(r"/\*.*?\*/", "", CSS, flags=re.S))]
BAR = ".dashboard-home-shelf .shelf-bar"


def rule(selector):
    return next(body for name, body in RULES if name == selector)


class TheaterFilterTests(unittest.TestCase):
    def test_the_filter_row_is_a_card_colour_band_with_the_standard_gap(self):
        body = rule(BAR)
        self.assertIn("background: var(--dashboard-aside-bg);", body)
        self.assertIn("gap: var(--inner-space);", body)

    def test_a_chosen_filter_is_a_teal_chip_not_green_text(self):
        body = rule(BAR + " .dashboard-activity-filter.active")
        self.assertIn("background: var(--primary-5);", body)
        self.assertIn("color: var(--text);", body)
        self.assertNotIn("crumb", body)
        light = rule(':root[data-theme="light"] ' + BAR + " .dashboard-activity-filter.active")
        self.assertIn("color: #fff;", light)

    def test_on_a_wide_screen_the_panel_wraps_its_contents(self):
        body = "".join(b for name, b in RULES if name.endswith(".shelf-page .dashboard-home .dashboard-home-recent"))
        for line in ("inline-size: max-content;", "translate: -50% 0;"):
            self.assertIn(line, body)

    def test_the_thumb_row_keeps_the_row_template_spacing(self):
        self.assertNotIn("--theater-air", CSS)
        self.assertFalse([name for name, _ in RULES if ".dashboard-home-shelf .dashboard-home-library-covers," in name])

    def test_the_progress_bar_sits_a_standard_gap_above_the_cover(self):
        flow = rule(".dashboard-home-shelf .shelf-cover-flow")
        self.assertIn("inset-block-end: calc(100% + var(--inner-space));", flow)
        self.assertIn("overflow: visible;", rule(".dashboard-home-shelf .shelf-row .dashboard-home-library-cover"))

    def test_the_footer_starts_below_the_first_screen(self):
        self.assertIn("body[data-shelf-page] .app-main {\n    min-block-size: 100dvh;", CSS)

    def test_the_backdrop_stands_still_and_fades_out_behind_the_hero(self):
        box = rule(".shelf-glass")
        self.assertIn("z-index: -1;", box)
        self.assertIn("position: absolute;", box)
        self.assertIn("#000 8%, #000 75%", box)
        self.assertIn("display: none;", rule(".shelf-glass[hidden]"))
        self.assertIn("inline-size: calc(var(--wrap-start, 25%) - 1rem);", rule(".shelf-glass-view > .is-left"))
        for side, edge, way, fade in ((".is-left", "left", "right", 12), (".is-right", "right", "left", 16)):
            picture = rule(".shelf-glass-view > " + side)
            self.assertIn("object-position: %s center;" % edge, picture)
            self.assertIn("mask-image: linear-gradient(to %s, #000 calc(100%% - %drem), transparent);" % (way, fade), picture)
        self.assertNotIn("shelf-drift", CSS)
        self.assertNotIn(".shelf-glass::after", CSS)
        self.assertIn("filter: brightness(.75);", rule(".shelf-glass-view"))
        self.assertIn("opacity: .85;", rule(".shelf-glass-view.is-on"))

if __name__ == "__main__":
    unittest.main()
