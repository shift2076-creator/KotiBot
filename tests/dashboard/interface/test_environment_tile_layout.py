"""Home weather tile: hero, forecast, six readings, the arc, then the room band."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
CSS = (ROOT / "static/css/style.css").read_text()
JS = (ROOT / "static/js/dashboard-render.js").read_text()


def rule(selector):
    match = re.search(re.escape(selector) + r"\s*\{([^}]*)\}", CSS)
    assert match, selector
    return match.group(1)


class EnvironmentTileLayout(unittest.TestCase):
    def test_readings_are_six_across_or_three_by_two_with_no_borders(self):
        self.assertIn("grid-template-columns: repeat(3, minmax(0, 1fr));", rule(".dashboard-home-environment-gauges"))
        self.assertIn("@container home-column (min-width: 34rem) {\n  .dashboard-home-environment-gauges {\n"
                      "    grid-template-columns: repeat(6, minmax(0, 1fr));", CSS)
        section = CSS[CSS.index("Home weather tile only"):CSS.index(".dashboard-home-environment-metric {")]
        self.assertNotRegex(section, r"(?<!-radius)\bborder:\s*[1-9]")

    def test_the_condition_sits_to_the_right_of_the_temperature(self):
        hero = rule(".dashboard-home-environment-section .dashboard-home-environment-metric.dashboard-home-environment-metric-hero")
        self.assertIn("grid-template-columns: auto auto minmax(0, 1fr);", hero)
        self.assertNotIn("grid-template-rows", hero)

    def test_circles_keep_the_site_wide_size(self):
        body = rule(".dashboard-home-environment-circle")
        self.assertIn("inline-size: var(--control-size);", body)
        self.assertIn("block-size: var(--control-size);", body)

    def test_the_room_band_reaches_the_card_foot_in_the_band_colour(self):
        self.assertIn("padding-block-end: 0;", rule(".dashboard-home .dashboard-home-environment-section"))
        band = rule(".dashboard-home-environment-rooms")
        self.assertIn("background: var(--dashboard-band-bg, var(--dashboard-footer-bg));", band)
        self.assertIn("margin-inline: calc(1px - var(--outer-space));", band)

    def test_the_clouds_turn_slowly_unless_motion_is_reduced(self):
        self.assertIn("animation: dashboard-home-environment-drift 180s linear infinite;",
                      rule(".dashboard-home-environment-drift"))
        self.assertIn("@media (prefers-reduced-motion: reduce) {\n  .dashboard-home-environment-drift {\n"
                      "    animation: none;", CSS)

    def test_the_parts_are_spaced_like_the_media_cards(self):
        self.assertIn("gap: var(--outer-space);", rule(".dashboard-home .dashboard-home-environment-section"))

    def test_the_arc_stands_as_tall_as_a_row_of_buttons(self):
        self.assertIn("block-size: calc(var(--control-size) * 2);", rule("\n.dashboard-home-environment-sky"))
        self.assertNotIn("border", rule(".dashboard-home-environment-arc"))
        self.assertIn("inline-size: min(100%, calc(var(--control-size) * 8));", rule("\n.dashboard-home-environment-sky"))

    def test_the_percentage_rings_are_teal_and_the_leaf_is_green(self):
        self.assertIn('[data-environment-gauge="precip"] .dashboard-home-environment-ring {\n  color: var(--tetrad-teal);', CSS)
        leaf = rule('.dashboard-home-environment-section [data-environment-gauge="air_quality"] .dashboard-home-environment-glyph')
        self.assertIn("color: var(--tetrad-green);", leaf)
        self.assertIn("color: var(--environment-aqi-color, var(--normal));",
                      rule('[data-environment-gauge="air_quality"] .dashboard-home-environment-ring'))

    def test_the_droplets_are_white_and_ocean_blue_on_light(self):
        self.assertIn('.dashboard-home-environment-room-humidity .koti-icon {\n  color: #fff;', CSS)
        self.assertIn('[data-theme="light"] .dashboard-home-environment-section .dashboard-home-environment-room-humidity '
                      '.koti-icon {\n  color: #1F5C99;', CSS)

    def test_the_umbrella_is_white_black_on_light_with_a_brown_handle(self):
        self.assertIn("fill: #fff;", rule("\n.dashboard-home-environment-umbrella-canopy"))
        self.assertIn("fill: #000;", rule('[data-theme="light"] .dashboard-home-environment-umbrella-canopy'))
        self.assertIn("fill: #B07A50;", rule(".dashboard-home-environment-umbrella-handle"))
        # Only the rings' own drawings are laid over the circle; the umbrella sits in its middle.
        self.assertIn(".dashboard-home-environment-ring > svg:not(.dashboard-home-environment-glyph) {", CSS)

    def test_the_globe_has_a_darker_sea(self):
        globe = rule('.dashboard-home-environment-section [data-environment-gauge="cloud"] .dashboard-home-environment-glyph')
        self.assertIn("color: #1F5C99;", globe)
        self.assertIn("#7FCF83", globe)

    def test_only_the_hero_uses_title_type(self):
        section = CSS[CSS.index("Home weather tile only"):CSS.index(".dashboard-home-environment-metric {")]
        self.assertEqual(section.count("var(--dashboard-title-size)"), 1)

    def test_the_new_glyphs_are_registered(self):
        icons = (ROOT / "static/css/kotibot-icons.css").read_text()
        for name in ("earth-americas",):
            self.assertTrue((ROOT / f"static/img/dashboard-icons/fas__{name}.svg").is_file())
            self.assertIn(f'.koti-fa-{name} {{ --koti-icon-url: url("../img/dashboard-icons/fas__{name}.svg"); }}', icons)

    def test_the_environment_window_keeps_its_bordered_groups(self):
        body = rule(".dashboard-home-environment-group")
        self.assertIn("border: 1px solid var(--border);", body)
        self.assertIn("background: var(--background-preview);", body)
        self.assertIn("repeat(2, minmax(0, 1fr))", rule(".dashboard-home-environment-grid"))

    def test_the_live_home_card_uses_the_tile(self):
        live = (ROOT / "subsystems/environment/static/js/environment-render.js").read_text()
        self.assertIn("return window.dashboardHomeEnvironmentTileHtml();", live)
        self.assertIn("window.dashboardHomeEnvironmentTileHtml = dashboardHomeEnvironmentLoadingSection;", JS)


if __name__ == "__main__":
    unittest.main()
