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
        self.assertIn("font-weight: 700;", body)

    def test_the_smart_home_card_has_no_settings_buttons(self):
        self.assertIn('.smart-zones :is(.tapo-settings-open, .room-light-settings, [data-dashboard-action="open-dashboard-client-settings"]) {\n  display: none !important;', CSS)


if __name__ == "__main__":
    unittest.main()
