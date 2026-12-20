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
    def test_the_title_is_the_shared_card_title_and_the_link(self):
        self.assertIn('class="dashboard-home-nowplaying-brand">${window.dashboardIconHtml("cloud", "dashboard-home-mode-icon")}'
                      '<h2 class="dashboard-home-nowplaying-title">Weather</h2>', JS)
        self.assertIn("cursor: pointer;", rule(".dashboard-home-environment-head > .dashboard-home-nowplaying-brand"))
        self.assertNotIn("metric-hero", CSS.split(".dashboard-home-environment-metric {")[0])

    def test_all_seven_sit_in_three_columns_with_the_earth_in_the_middle(self):
        self.assertIn("align-items: center;", rule(".dashboard-home-environment-gauges:has(> .dashboard-home-environment-gauges-column)"))
        self.assertIn("flex-direction: column;", rule(".dashboard-home-environment-gauges-column"))
        self.assertIn("gap: calc(var(--outer-space) * 2);", rule(".dashboard-home-environment-gauges-column.is-middle"))

    def test_readings_are_three_by_two_and_share_a_centred_board_with_the_rooms(self):
        gauges = rule(".dashboard-home-environment-gauges")
        self.assertIn("flex-wrap: wrap;", gauges)
        self.assertIn("justify-content: center;", gauges)
        self.assertIn("calc(var(--control-size) * 84 / 44 * 3 + var(--inner-space) * .5 * 2)", gauges)
        board = rule(".dashboard-home-environment-board")
        self.assertIn("grid-area: board;", board)
        self.assertIn("flex-wrap: wrap;", board)
        self.assertIn("justify-content: center;", board)
        tile = rule(".dashboard-home .dashboard-home-environment-section")
        self.assertIn('grid-template-areas: "hero" "forecast" "board";', tile)
        self.assertNotIn("min-width: 34rem) {\n  .dashboard-home .dashboard-home-environment-section", CSS)

    def test_each_round_holds_its_icon_under_its_arc_with_no_circle(self):
        body = rule(".dashboard-home-environment-round")
        self.assertIn("inline-size: var(--control-size);", body)
        self.assertIn("block-size: var(--control-size);", body)
        self.assertNotIn("border-radius", body)
        self.assertNotIn("background", body)
        glyph = rule(".dashboard-home-environment-section .dashboard-home-environment-glyph")
        self.assertIn("--icon-size: var(--circle-glyph-size);", glyph)
        globe = rule('.dashboard-home-environment-section [data-environment-gauge="cloud"] .dashboard-home-environment-glyph')
        self.assertIn("--icon-size: calc(var(--control-size) * .8)", globe)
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

    def test_each_room_is_a_house_in_the_band_colour_filled_down_then_across(self):
        rooms = rule(".dashboard-home-environment-rooms")
        self.assertIn("grid-template-rows: repeat(2, auto);", rooms)
        self.assertIn("grid-auto-flow: column;", rooms)
        self.assertIn("gap: calc(var(--outer-space) * 1.5) calc(var(--inner-space) * .5);", rooms)
        room = rule(".dashboard-home-environment-room")
        self.assertIn("flex-direction: column;", room)
        house = rule(".dashboard-home-environment-room::before")
        self.assertIn("background: var(--dashboard-band-bg, var(--dashboard-footer-bg));", house)
        self.assertIn('mask: url("../img/dashboard-icons/koti__footer-house.svg") center / 100% 100% no-repeat;', house)
        self.assertNotIn("border-radius", house)
        round_ = rule(".dashboard-home-environment-room-round")
        self.assertIn("block-size: calc(var(--control-size) * 58 / 44);", round_)
        self.assertIn("--dashboard-home-text-weight: 700;", rule(".dashboard-home-environment-room-temp"))
        self.assertNotIn("padding-block-end: 0;", rule(".dashboard-home .dashboard-home-environment-section"))

    def test_rooms_are_always_two_rows_like_the_readings(self):
        rooms = rule(".dashboard-home-environment-rooms")
        self.assertIn("grid-template-rows: repeat(2, auto);", rooms)
        self.assertIn("grid-auto-flow: column;", rooms)
        self.assertNotIn("--room-columns", CSS + JS)
        self.assertIn('data-rooms="${shown.length}"', JS)

    def test_few_rooms_run_across_when_they_would_sit_above_the_readings(self):
        self.assertIn('@container dashboard-weather (inline-size < 24.5rem) {\n  .dashboard-home-environment-rooms:is([data-rooms="2"], [data-rooms="3"]) {\n    grid-template-rows: auto;', CSS)
        self.assertIn("@container dashboard-weather (inline-size < 30rem) {\n  .dashboard-home-environment-board:has(", CSS)

    def test_the_globe_is_a_fifth_smaller_and_every_value_line_rises_by_the_space(self):
        self.assertIn("--icon-size: calc(var(--control-size) * .8);", CSS[CSS.index('[data-environment-gauge="cloud"] .dashboard-home-environment-glyph {'):])
        rise = "margin-block-end: calc(var(--inner-space) * .5 - var(--control-size) * 4.4 / 44);"
        self.assertIn(rise, rule(".dashboard-home-environment-ring"))
        self.assertIn(rise, rule(".dashboard-home-environment-room-round"))

    def test_the_sunset_has_its_own_orange_icon(self):
        self.assertIn("koti-icon-lighting-sundown dashboard-home-environment-glyph is-sunset", JS)
        self.assertIn('[data-environment-gauge="sun"] .dashboard-home-environment-glyph.is-sunset {\n  color: var(--orange-4);', CSS)

    def test_four_readings_are_two_by_two_and_four_across_in_a_wide_card(self):
        self.assertIn("nth-child(4):last-child) {\n  inline-size: calc(var(--control-size) * 84 / 44 * 2 + var(--inner-space) * .5);", CSS)
        self.assertIn("@container dashboard-weather (inline-size >= 34rem) {", CSS)

    def test_the_rings_take_their_colour_from_the_reading(self):
        self.assertIn(".dashboard-home-environment-fill {\n  stroke: var(--gauge-color, var(--subdued-control));", CSS)
        leaf = rule('.dashboard-home-environment-section [data-environment-gauge="air_quality"] .dashboard-home-environment-glyph')
        self.assertIn("color: var(--tetrad-green);", leaf)
        self.assertIn("--gauge-color: var(--environment-aqi-color, var(--normal));", rule('[data-environment-gauge="air_quality"]'))

    def test_the_sun_and_moon_dots_are_subdued(self):
        for name in ("sun", "night", "moon"):
            self.assertIn(f".dashboard-home-environment-{name}-dot", CSS)
        self.assertIn("  fill: var(--subdued-control);\n}\n\n.dashboard-home-environment-moon-dark", CSS)
        self.assertNotIn("tetrad-teal", CSS[CSS.index("Home weather tile only"):CSS.index(".dashboard-home-environment-moon-dark")])

    def test_the_umbrella_is_white_black_on_light_with_a_brown_handle(self):
        self.assertIn("fill: #fff;", rule("\n.dashboard-home-environment-umbrella-canopy"))
        self.assertIn("fill: #000;", rule('[data-theme="light"] .dashboard-home-environment-umbrella-canopy'))
        self.assertIn("fill: #B07A50;", rule(".dashboard-home-environment-umbrella-handle"))

    def test_the_parts_are_spaced_like_the_media_cards(self):
        self.assertIn("gap: var(--outer-space);", rule(".dashboard-home .dashboard-home-environment-section"))

    def test_the_droplets_are_white_and_ocean_blue_on_light(self):
        both = ":is(.dashboard-home-environment-room-humidity, .dashboard-home-environment-gauge-humidity) .koti-icon"
        self.assertIn(f".dashboard-home-environment-section {both} {{\n  color: #fff;", CSS)
        self.assertIn(f'[data-theme="light"] .dashboard-home-environment-section {both} {{\n  color: #1F5C99;', CSS)

    def test_the_globe_has_a_darker_sea(self):
        globe = rule('.dashboard-home-environment-section [data-environment-gauge="cloud"] .dashboard-home-environment-glyph')
        self.assertIn("color: #1F5C99;", globe)
        self.assertIn("#7FCF83", globe)

    def test_the_tile_sets_no_title_type_of_its_own(self):
        section = CSS[CSS.index("Home weather tile only"):CSS.index(".dashboard-home-environment-metric {")]
        self.assertEqual(section.count("var(--dashboard-title-size)"), 0)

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


    def test_the_paragraph_is_indented_one_space_from_each_side(self):
        self.assertIn("padding-inline: var(--outer-space);", rule(".dashboard-home-environment-forecast"))

    def test_the_tile_has_more_whitespace_than_the_bare_rows_of_other_cards(self):
        start = CSS.index(".dashboard-home .dashboard-home-environment-section {")
        tile = CSS[start:CSS.index("}", start)]
        self.assertIn("row-gap: calc(var(--outer-space) * 2);", tile)
        self.assertIn("padding-block: calc(var(--outer-space) * 1.5);", tile)
        start = CSS.index(".dashboard-home-environment-gauges {")
        self.assertIn("gap: calc(var(--outer-space) * 1.5) calc(var(--inner-space) * .5);", CSS[start:CSS.index("}", start)])


if __name__ == "__main__":
    unittest.main()
