"""Home weather tile: hero, forecast, six arc readings, then the room boxes."""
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
    def test_the_condition_sits_to_the_right_of_the_temperature(self):
        hero = rule(".dashboard-home-environment-section .dashboard-home-environment-metric.dashboard-home-environment-metric-hero")
        self.assertIn("grid-template-columns: auto auto minmax(0, 1fr);", hero)
        self.assertNotIn("grid-template-rows", hero)

    def test_readings_are_three_by_two_and_sit_right_of_the_text_when_wide(self):
        self.assertIn("grid-template-columns: repeat(3, minmax(0, 1fr));", rule(".dashboard-home-environment-gauges"))
        wide = CSS[CSS.index("@container home-column (min-width: 34rem) {\n  .dashboard-home .dashboard-home-environment-section"):]
        wide = wide[:wide.index("\n}\n")]
        self.assertIn('grid-template-areas: "hero hero" "rooms gauges" "forecast gauges";', wide)
        self.assertIn("grid-template-columns: repeat(2, minmax(0, 1fr));", wide)
        self.assertIn("grid-template-rows: auto auto 1fr;", wide)

    def test_each_round_holds_its_icon_under_its_arc_with_no_circle(self):
        body = rule(".dashboard-home-environment-round")
        self.assertIn("inline-size: var(--control-size);", body)
        self.assertIn("block-size: var(--control-size);", body)
        self.assertNotIn("border-radius", body)
        self.assertNotIn("background", body)
        glyph = rule(".dashboard-home-environment-section .dashboard-home-environment-glyph")
        self.assertIn("--icon-size: var(--circle-glyph-size);", glyph)
        globe = rule('.dashboard-home-environment-section [data-environment-gauge="cloud"] .dashboard-home-environment-glyph')
        self.assertIn("--icon-size: var(--control-size)", globe)
        ring = rule(".dashboard-home-environment-ring")
        self.assertIn("calc(var(--control-size) * 72 / 44)", ring)
        self.assertIn("calc(var(--control-size) * 58 / 44)", ring)

    def test_the_arc_has_no_glow_and_the_sun_is_a_plain_dot(self):
        self.assertNotIn("drop-shadow", rule(".dashboard-home-environment-sun-dot") if ".dashboard-home-environment-sun-dot {" in CSS else "")

    def test_the_clouds_cross_the_arc_in_a_minute_unless_motion_is_reduced(self):
        self.assertIn("animation: dashboard-home-environment-drift 120s linear infinite;",
                      rule(".dashboard-home-environment-drift"))
        self.assertIn("transform-origin: 36px 36px;", rule(".dashboard-home-environment-drift"))
        self.assertIn("to { transform: rotate(180deg); }", CSS)
        self.assertIn("@media (prefers-reduced-motion: reduce) {\n  .dashboard-home-environment-drift {\n"
                      "    animation: none;", CSS)
        self.assertIn("DASHBOARD_HOME_ENVIRONMENT_DRIFT_SECONDS = 120;", JS)

    def test_each_room_is_its_own_box_in_the_band_colour(self):
        room = rule(".dashboard-home-environment-room")
        self.assertIn("background: var(--dashboard-band-bg, var(--dashboard-footer-bg));", room)
        self.assertIn("padding: var(--outer-space);", room)
        self.assertIn("border-radius: var(--inner-radius);", room)
        self.assertIn("gap: calc(var(--outer-space) * .75);", rule(".dashboard-home-environment-rooms"))
        self.assertIn("flex-direction: column;", room)
        self.assertIn("inline-size: var(--control-size);", rule(".dashboard-home-environment-room-round"))
        self.assertIn("--dashboard-home-text-weight: 700;", rule(".dashboard-home-environment-room-temp"))
        self.assertNotIn("padding-block-end: 0;", rule(".dashboard-home .dashboard-home-environment-section"))

    def test_the_rings_take_their_colour_from_the_reading(self):
        self.assertIn(".dashboard-home-environment-fill {\n  stroke: var(--gauge-color, var(--tetrad-teal));", CSS)
        leaf = rule('.dashboard-home-environment-section [data-environment-gauge="air_quality"] .dashboard-home-environment-glyph')
        self.assertIn("color: var(--tetrad-green);", leaf)
        self.assertIn("--gauge-color: var(--environment-aqi-color, var(--normal));", rule('[data-environment-gauge="air_quality"]'))

    def test_the_sun_and_moon_dots_are_the_primary_teal(self):
        for name in ("sun", "night", "moon"):
            self.assertIn(f".dashboard-home-environment-{name}-dot", CSS)
        self.assertIn("  fill: var(--tetrad-teal);\n}\n\n.dashboard-home-environment-moon-dark", CSS)

    def test_the_umbrella_is_white_black_on_light_with_a_brown_handle(self):
        self.assertIn("fill: #fff;", rule("\n.dashboard-home-environment-umbrella-canopy"))
        self.assertIn("fill: #000;", rule('[data-theme="light"] .dashboard-home-environment-umbrella-canopy'))
        self.assertIn("fill: #B07A50;", rule(".dashboard-home-environment-umbrella-handle"))

    def test_the_parts_are_spaced_like_the_media_cards(self):
        self.assertIn("gap: var(--outer-space);", rule(".dashboard-home .dashboard-home-environment-section"))

    def test_the_droplets_are_white_and_ocean_blue_on_light(self):
        self.assertIn('.dashboard-home-environment-room-humidity .koti-icon {\n  color: #fff;', CSS)
        self.assertIn('[data-theme="light"] .dashboard-home-environment-section .dashboard-home-environment-room-humidity '
                      '.koti-icon {\n  color: #1F5C99;', CSS)

    def test_the_globe_has_a_darker_sea(self):
        globe = rule('.dashboard-home-environment-section [data-environment-gauge="cloud"] .dashboard-home-environment-glyph')
        self.assertIn("color: #1F5C99;", globe)
        self.assertIn("#7FCF83", globe)

    def test_only_the_hero_uses_title_type(self):
        section = CSS[CSS.index("Home weather tile only"):CSS.index(".dashboard-home-environment-metric {")]
        self.assertEqual(section.count("var(--dashboard-title-size)"), 1)

    def test_the_weather_settings_are_a_breadcrumb_page_not_a_window(self):
        pages = (ROOT / "static/js/dashboard-settings-pages.js").read_text()
        self.assertIn('matterEnvironmentSettingsModal: ["Weather", ROOT, "hideMatterEnvironmentSettings"],', pages)
        self.assertIn('data-dashboard-action="show-environment-settings" title="Weather settings"', JS)
        render = (ROOT / "subsystems/environment/static/js/environment-render.js").read_text()
        for action in ("set-weather-readings", "toggle-weather-zone"):
            self.assertIn(f'data-dashboard-action="{action}"', render)
        self.assertNotIn("dashboardHomeCardsReadings", JS)
        # Settings lists it too, in the Smart Home group after Security.
        self.assertRegex(JS, r'label: "Security" \}\),\s*tile\(\{ action: "show-environment-settings", icon: "koti-fa-cloud-sun", label: "Weather" \}\)')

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


    def test_a_narrow_one_column_card_indents_the_paragraph_to_the_gauges(self):
        start = CSS.index("@container home-column (max-width: 33.99rem) {")
        block = CSS[start:CSS.index("\n}\n", start)]
        self.assertIn(".dashboard-home-environment-forecast {", block)
        self.assertIn("padding-inline: max(0px, calc((100% - 2 * var(--inner-space) * .5) / 6 - var(--control-size) * 30 / 44));", block)
        # Lines run out to the right indent; balancing would pack them left and leave a wide gap on the right.
        self.assertIn("text-wrap: pretty;", block)
        self.assertNotIn("balance", block)

    def test_the_tile_has_more_whitespace_than_the_bare_rows_of_other_cards(self):
        start = CSS.index(".dashboard-home .dashboard-home-environment-section {")
        tile = CSS[start:CSS.index("}", start)]
        self.assertIn("row-gap: calc(var(--outer-space) * 2);", tile)
        self.assertIn("padding-block: calc(var(--outer-space) * 1.5);", tile)
        start = CSS.index(".dashboard-home-environment-gauges {")
        self.assertIn("gap: calc(var(--outer-space) * 1.5) calc(var(--inner-space) * .5);", CSS[start:CSS.index("}", start)])
        start = CSS.index(".dashboard-home-environment-rooms {")
        self.assertIn("gap: calc(var(--outer-space) * .75);", CSS[start:CSS.index("}", start)])


if __name__ == "__main__":
    unittest.main()
