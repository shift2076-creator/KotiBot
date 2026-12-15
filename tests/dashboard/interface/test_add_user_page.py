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

    def test_it_asks_for_name_email_and_role_and_never_shows_on_off(self):
        for text in ("Name", "Email", "Role", "No access", "Create invitation", "Cancel invitation"):
            self.assertIn(text, self.page)
        self.assertNotIn('"On"', self.page)


if __name__ == "__main__":
    unittest.main()
