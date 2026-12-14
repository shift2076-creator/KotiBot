"""Home weather tile: hero, forecast, four columns of readings, the arc, then the room band."""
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
    def test_readings_are_four_columns_with_no_borders(self):
        self.assertIn("grid-template-columns: repeat(4, minmax(0, 1fr));", rule(".dashboard-home-environment-gauges"))
        section = CSS[CSS.index("Home weather tile only"):CSS.index(".dashboard-home-environment-metric {")]
        self.assertNotRegex(section, r"border:\s*[1-9]")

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

    def test_the_clouds_turn_very_slowly_and_stop_for_reduced_motion(self):
        self.assertIn("180s linear infinite", rule(".dashboard-home-environment-drift"))
        self.assertIn("animation: none;", CSS[CSS.index("@keyframes dashboard-home-environment-drift"):][:400])

    def test_the_new_glyphs_are_registered(self):
        icons = (ROOT / "static/css/kotibot-icons.css").read_text()
        for name in ("umbrella", "earth-americas"):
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
