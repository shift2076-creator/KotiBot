import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


class ServicesSharedNameTests(unittest.TestCase):
    def setUp(self):
        self.source = (ROOT / "static/js/dashboard-services.js").read_text(encoding="utf-8")

    def test_the_shared_sign_in_user_name_starts_as_family(self):
        self.assertIn('const SHARED_NAME = "family";', self.source)

    def test_only_the_shared_fields_use_it_and_a_saved_name_wins(self):
        self.assertIn('app.username || (prefix === "shared" ? SHARED_NAME : "")', self.source)
        self.assertEqual(self.source.count("SHARED_NAME"), 2)


class ServicesCardTests(unittest.TestCase):
    def setUp(self):
        self.source = (ROOT / "static/js/dashboard-services.js").read_text(encoding="utf-8")
        self.events = (ROOT / "static/js/dashboard-events.js").read_text(encoding="utf-8")
        self.css = (ROOT / "static/css/style.css").read_text(encoding="utf-8")

    def test_the_sign_ins_live_in_the_dropdown_and_the_share_button_is_gone(self):
        self.assertNotIn("service-sharing", self.source + self.events)
        self.assertIn('signInFields("shared", common, "User sign-in")', self.source)
        self.assertIn('common ? "Admin sign-in" : ""', self.source)

    def test_disconnect_is_a_text_button_beside_save(self):
        self.assertIn('data-dashboard-action="service-disconnect" data-service="${key}">Disconnect</button>', self.source)
        self.assertIn("<span></span><span>${disconnect}${save}</span>", self.source)
        self.assertNotIn("koti-fa-ban", self.source)

    def test_on_off_is_a_power_button_and_open_and_expand_are_bare_icons(self):
        self.assertIn('"koti-fa-power-off"', self.source)
        self.assertIn("service-plain service-open", self.source)
        self.assertIn('${isOpen ? "Close" : "Open"} ${name} settings`, ` aria-expanded="${isOpen}"`, true)', self.source)

    def test_the_card_uses_the_primary_colour_and_the_subdued_control(self):
        self.assertIn('.service-card .service-button[aria-pressed="true"] {\n  background: var(--primary-5);', self.css)
        self.assertIn("color: var(--subdued-control);", self.css[self.css.index(".service-card .service-button.service-plain {"):][:200])
        self.assertIn("calc(var(--control-icon-size) * .8)", self.css)


if __name__ == "__main__":
    unittest.main()


class SteamTileTests(unittest.TestCase):
    def test_steam_is_only_in_services_not_a_my_content_tile(self):
        render = (ROOT / "static/js/dashboard-render.js").read_text(encoding="utf-8")
        events = (ROOT / "static/js/dashboard-events.js").read_text(encoding="utf-8")
        self.assertNotIn("show-steam", render + events)


class ServicesTileGroupTests(unittest.TestCase):
    def test_the_services_tile_is_in_system_and_not_in_my_content(self):
        render = (ROOT / "static/js/dashboard-render.js").read_text(encoding="utf-8")
        mine = render.split('dashboardSettingsGroupHtml("My Content"')[1].split('dashboardSettingsGroupHtml("People"')[0]
        system = render.split('dashboardSettingsGroupHtml("System"')[1]
        self.assertNotIn("show-services", mine)
        self.assertIn('label: "Services"', system)
