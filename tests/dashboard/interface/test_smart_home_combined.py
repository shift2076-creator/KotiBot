import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


class SmartHomeCombinedTests(unittest.TestCase):
    def setUp(self):
        self.state = read("static/js/dashboard-state.js")
        self.render = read("static/js/dashboard-render.js")
        self.actions = read("static/js/dashboard-actions.js")
        self.events = read("static/js/dashboard-events.js")
        self.css = read("static/css/style.css")
        self.template = read("templates/index.html")

    def test_the_page_exists_only_for_a_combined_account(self):
        self.assertIn('"smarthome"].includes(clean)', self.state)
        self.assertIn('data-smart-home-view="combined"', self.template)
        self.assertIn('!combined && page === "smarthome"', self.state)

    def test_separate_pages_open_the_combined_page_with_that_filter(self):
        self.assertIn('combined && ["controls", "monitor", "sensors"].includes(page)', self.state)
        self.assertIn("document.body.dataset.smartHomeFilter = page;", self.state)

    def test_the_footer_swaps_three_buttons_for_one(self):
        self.assertIn("asideRenderSmartHomeToggle", self.render)
        self.assertIn("${combinedView ? `", self.render)
        self.assertIn('"aside-render-smarthome"', self.events)
        self.assertIn("window.showRenderSmartHome", self.actions)

    def test_the_appearance_tile_saves_to_the_account(self):
        self.assertIn('id: "dashboardSmartHomeViewToggle"', self.render)
        self.assertIn('"toggle-dashboard-smart-home-view"', self.events)
        self.assertIn("/api/security/my-smart-home-view", self.actions)

    def test_every_device_type_is_visible_and_zones_keep_room_actions(self):
        self.assertIn("if (S.renderSmartHome) {\n    return isCamera || actionOnly", self.render)
        # Room power and favourite buttons are blanked only for Monitor and Sensors.
        self.assertIn("const renderedRoomActions = S.renderMonitors || S.renderSensors", self.render)

    def test_the_filter_only_sets_a_body_attribute(self):
        self.assertIn('data-dashboard-action="set-smart-home-filter"', self.render)
        self.assertIn('"set-smart-home-filter"', self.events)
        self.assertIn('[data-smart-home-filter="monitor"]', self.css)

    def test_a_direct_load_of_the_combined_page_loads_every_page_dependency(self):
        main = read("static/js/dashboard-main.js")

        self.assertIn('["monitor", "sensors", "smarthome"].includes(pageMode) &&\n    typeof window.syncMatterRoomEnvironmentHeader', main)
        self.assertIn('pageMode === "controls" || pageMode === "smarthome") && window.KOTIBOT_TAPO_ENABLED', main)
        self.assertIn('pageMode !== "monitor" && pageMode !== "smarthome"', main)
        self.assertIn('pageMode === "controls" || pageMode === "smarthome";', main)

    def test_the_combined_page_css_is_flat_and_solid(self):
        start = self.css.index("/* Smart Home, combined page")
        block = self.css[start:]
        self.assertEqual(set(re.findall(r"box-shadow:\s*([^;]+);", block)), {"none"})
        self.assertLessEqual(set(re.findall(r"\bborder:\s*([^;]+);", block)), {"0", "0 !important"})
        self.assertNotRegex(block, r"rgba?\(|transparent")
        self.assertIn("repeating-linear-gradient", block)
        for name in ("--smart-ctl", "--smart-cam", "--smart-sen"):
            self.assertIn(name, read("static/css/theme-dark.css"))
            self.assertIn(name, read("static/css/theme-light.css"))

    def test_smart_home_boxes_use_the_dashboard_card_values(self):
        block = self.css[self.css.index("/* Smart Home, combined page"):]
        for token in ("var(--dashboard-aside-bg)", "var(--outer-radius)", "var(--outer-space)", "var(--dashboard-title-size)"):
            self.assertIn(token, block)
        self.assertNotIn("--smart-tile", block)
        self.assertIn("--smart-line: var(--dashboard-aside-bg);", read("static/css/theme-dark.css"))

    def test_the_title_icon_is_the_power_button_and_the_card_has_no_other(self):
        render = read("subsystems/client-tapo/static/js/tapo-render.js")
        self.assertIn("iconHtml: titleIconHtml", render)
        self.assertIn('${iconHtml ? "tapo-title-power" : "icon-btn"}', render)
        card = render[render.index("const titleHtml = supportsPower"):]
        self.assertNotIn("renderTapoPowerButton(", card[card.index("${powerButtonsHtml}") - 400:card.index("${powerButtonsHtml}")])


if __name__ == "__main__":
    unittest.main()
