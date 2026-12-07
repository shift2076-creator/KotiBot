from tempfile import TemporaryDirectory
import unittest

from tests.security.access.test_roles import PASSWORD, SAME, make, sign_in


class SmartHomeViewTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.security, self.app = make(temp.name)
        self.security.set_dashboard_login("owner@example.com", PASSWORD)
        self.security.add_dashboard_user("kid@example.com", PASSWORD)

    def post(self, client, view):
        return client.post("/api/security/my-smart-home-view", json={"view": view}, headers=SAME)

    def test_a_plain_user_can_change_only_their_own_view(self):
        kid = sign_in(self.security, self.app, "kid@example.com")
        self.assertEqual(self.post(kid, "combined").get_json(), {"ok": True, "view": "combined"})
        users = self.security.state["dashboard_users"]
        self.assertEqual(users["kid@example.com"]["smart_home_view"], "combined")
        self.assertNotIn("smart_home_view", users["owner@example.com"])

    def test_it_defaults_to_separate_and_rejects_other_values(self):
        kid = sign_in(self.security, self.app, "kid@example.com")
        self.assertEqual(self.post(kid, "tiles").status_code, 400)
        self.assertNotIn("smart_home_view", self.security.state["dashboard_users"]["kid@example.com"])
        self.post(kid, "combined")
        self.assertEqual(self.post(kid, "separate").get_json()["view"], "separate")

    def test_the_choice_is_written_only_when_it_changes(self):
        kid = sign_in(self.security, self.app, "kid@example.com")
        self.post(kid, "combined")
        saves = []
        original = self.security._save_state
        self.security._save_state = lambda *a, **k: (saves.append(1), original(*a, **k))[1]
        self.post(kid, "combined")
        self.assertEqual(saves, [])

    def test_signed_out_requests_are_refused(self):
        self.assertIn(self.post(self.app.test_client(), "combined").status_code, (401, 403))


if __name__ == "__main__":
    unittest.main()
