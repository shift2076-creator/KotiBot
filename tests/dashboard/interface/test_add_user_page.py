import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


class AddUserPageTests(unittest.TestCase):
    def setUp(self):
        self.page = (ROOT / "static/js/dashboard-add-user.js").read_text(encoding="utf-8")
        self.events = (ROOT / "static/js/dashboard-events.js").read_text(encoding="utf-8")

    def test_every_action_the_page_draws_is_wired(self):
        for action in ("invite-role", "invite-mode", "invite-make", "invite-cancel", "invite-again"):
            self.assertIn(f'"{action}"', self.page)
            self.assertIn(f'"{action}": async', self.events)

    def test_the_old_family_and_guest_presets_are_gone(self):
        self.assertNotIn("invite-preset", self.page + self.events)
        self.assertNotIn("Family", self.page)

    def test_it_asks_for_name_and_role_never_an_email_and_never_shows_on_off(self):
        self.assertNotIn("Email", self.page)
        for text in ("Name", "Role", "No access", "Create invitation", "Cancel invitation"):
            self.assertIn(text, self.page)
        self.assertNotIn('"On"', self.page)

    def test_choices_sit_in_fixed_columns_individual_then_shared_then_no_access(self):
        self.assertIn('["isolated", "shared", "none"].map', self.page)

    def test_each_group_is_a_titled_card_and_smart_home_rows_have_their_own_icons(self):
        for group in ('"Media"', '"Office"', '"Smart Home"'):
            self.assertIn(group, self.page)
        self.assertIn("sort()", self.page)
        for key, icon in (("kotibot_controls", "koti-fa-toggle-on"), ("kotibot_monitor", "koti-fa-video")):
            self.assertIn(f'{key}: "{icon}"', self.page)


if __name__ == "__main__":
    unittest.main()
