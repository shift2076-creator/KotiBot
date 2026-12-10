from tempfile import TemporaryDirectory
import unittest

from subsystems.security.dashboard_layout import changed_layouts, public_layouts
from tests.security.access.test_roles import PASSWORD, SAME, make, sign_in


class DashboardLayoutTests(unittest.TestCase):
    def test_each_orientation_and_column_count_is_kept_apart(self):
        saved = changed_layouts(None, "home", "landscape", 3, [["a"], ["b"], []], ["c"])
        saved = changed_layouts(saved, "home", "landscape", 2, [["b"], ["a"]], ["c"])
        saved = changed_layouts(saved, "home", "portrait", 1, [["c", "b", "a"]], [])
        self.assertEqual(saved["home"]["landscape"], {
            "hidden": ["c"], "columns": {"3": [["a"], ["b"], []], "2": [["b"], ["a"]]}})
        self.assertEqual(saved["home"]["portrait"], {"hidden": [], "columns": {"1": [["c", "b", "a"]]}})

    def test_any_page_and_any_card_name_works(self):
        saved = changed_layouts(None, "smart-home", "portrait", 1, [["Living Room"]], ["Büro"])
        self.assertEqual(public_layouts(saved), saved)

    def test_anything_out_of_shape_is_refused(self):
        good = ("home", "landscape", 3, [["a"], [], []], [])
        for at, bad in ((0, "Home Page"), (0, None), (1, "sideways"), (1, ["landscape"]), (2, 1), (2, "3"),
                        (3, [["a"]]), (3, [["a"], ["a"], []]), (3, [[1], [], []]), (3, "abc"),
                        (4, ["a"]), (4, [""]), (4, ["x" * 101]), (4, [str(n) for n in range(101)])):
            args = list(good)
            args[at] = bad
            with self.subTest(at=at, bad=bad), self.assertRaises(ValueError):
                changed_layouts(None, *args)

    def test_the_number_of_pages_is_capped(self):
        saved = None
        for n in range(12):
            saved = changed_layouts(saved, f"page{n}", "portrait", 1, [[]], [])
        with self.assertRaises(ValueError):
            changed_layouts(saved, "one-more", "portrait", 1, [[]], [])

    def test_a_damaged_record_is_left_out(self):
        self.assertEqual(public_layouts("home"), {})
        self.assertEqual(public_layouts({"home": {"landscape": {"hidden": "a"}}}), {})
        self.assertEqual(public_layouts({"home": {"portrait": {"hidden": [], "columns": {"1": "a"}}}}),
                         {"home": {"portrait": {"hidden": [], "columns": {}}}})


class DashboardLayoutRouteTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.security, self.app = make(temp.name)
        self.security.set_dashboard_login("owner@example.com", PASSWORD)
        self.security.add_dashboard_user("kid@example.com", PASSWORD)

    def post(self, client, **changes):
        body = {"page": "home", "orientation": "portrait", "columns": 1, "cols": [["feed"]], "hidden": ["search"]}
        return client.post("/api/security/my-layout", json={**body, **changes}, headers=SAME)

    def test_a_plain_user_arranges_only_their_own_pages(self):
        kid = sign_in(self.security, self.app, "kid@example.com")
        self.assertEqual(self.post(kid).get_json()["layouts"]["home"]["portrait"]["hidden"], ["search"])
        users = self.security.state["dashboard_users"]
        self.assertIn("dashboard_layouts", users["kid@example.com"])
        self.assertNotIn("dashboard_layouts", users["owner@example.com"])

    def test_it_is_written_only_when_it_changes(self):
        kid = sign_in(self.security, self.app, "kid@example.com")
        self.post(kid)
        saves = []
        original = self.security._save_state
        self.security._save_state = lambda *a, **k: (saves.append(1), original(*a, **k))[1]
        self.post(kid)
        self.assertEqual(saves, [])

    def test_bad_and_signed_out_requests_are_refused(self):
        kid = sign_in(self.security, self.app, "kid@example.com")
        self.assertEqual(self.post(kid, columns=3).status_code, 400)
        self.assertNotIn("dashboard_layouts", self.security.state["dashboard_users"]["kid@example.com"])
        self.assertIn(self.post(self.app.test_client()).status_code, (401, 403))


if __name__ == "__main__":
    unittest.main()
