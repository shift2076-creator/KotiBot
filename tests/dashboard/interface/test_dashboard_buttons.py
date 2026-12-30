import re
import unittest
from pathlib import Path

CSS = (Path(__file__).resolve().parents[3] / "static/css/style.css").read_text(encoding="utf-8")


class DashboardButtonTests(unittest.TestCase):
    def test_device_names_are_standard_size_and_bold_on_every_smart_home_page(self):
        selector, body = re.search(r"\n(body:is\([^\n]*\.card-title) \{([^}]*)\}", CSS).groups()
        for page in ("home", "smarthome", "controls", "monitor", "sensors"):
            self.assertIn(f'[data-dashboard-page="{page}"]', selector)
        self.assertIn("font-size: var(--dashboard-text-size);", body)
        self.assertIn("font-weight: var(--dashboard-bold-weight);", body)

    def test_the_smart_home_card_has_no_settings_buttons(self):
        self.assertIn('.smart-zones :is(.tapo-settings-open, .room-light-settings, [data-dashboard-action="open-dashboard-client-settings"]) {\n  display: none !important;', CSS)

    def test_favourite_and_power_buttons_on_the_card_have_no_hover_fill_or_border(self):
        body = re.search(r"\.smart-zones :is\(\.tapo-scheme-toggle, \.room-light-power[^{]*:is\(:hover[^{]*\{([^}]*)\}", CSS).group(1)
        for line in ("background: none !important;", "border: 0 !important;", "box-shadow: none !important;"):
            self.assertIn(line, body)

    def test_card_menu_search_and_zone_buttons_cast_at_rest(self):
        self.assertIn(":where(.dashboard-home) .ui-icon-circle.card-tool,\n:where(.dashboard-home) .smart-home-pick-settings .koti-icon,", CSS)
        self.assertIn(".dashboard-home .smart-home-pick-settings:hover .koti-icon {", CSS)

    def test_a_pickers_menu_button_drops_the_box(self):
        self.assertIn(".smart-home-pick-box:has(> .smart-home-pick-settings:is(:hover, :focus-visible)) {\n  translate: none;\n  box-shadow: var(--link-box-shadow);", CSS)


if __name__ == "__main__":
    unittest.main()
