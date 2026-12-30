from tempfile import TemporaryDirectory
import unittest

from subsystems.security.dashboard_home import changed_prefs, public_prefs, stored_prefs
from tests.security.access.test_roles import PASSWORD, SAME, make, sign_in


class DashboardHomePrefsTests(unittest.TestCase):
    def test_everything_shows_with_one_row_until_changed(self):
        prefs = public_prefs(None)
        self.assertEqual((prefs["hidden"], prefs["now_off"], prefs["added_off"]), ([], [], []))
        self.assertEqual(set(prefs["rows"].values()), {1})
        self.assertEqual(stored_prefs(prefs), {})

    def test_presentation_and_lists_are_stored_only_when_changed(self):
        saved = None
        for part, value in (("pres", "added"), ("list.now.on", True), ("list.now.view", "beehive"),
                            ("list.now.rows", 3), ("list.added.labels", True)):
            saved = stored_prefs(changed_prefs(saved, "jukebox", part, value))
        self.assertEqual(saved, {"pres": {"jukebox": "added"}, "lists": {"jukebox": {
            "now": {"on": True, "view": "beehive", "rows": 3}, "added": {"labels": True}}}})
        for part, value in (("pres", "now"), ("list.now.on", False), ("list.now.view", "rows"),
                            ("list.now.rows", 1), ("list.added.labels", False)):
            saved = stored_prefs(changed_prefs(saved, "jukebox", part, value))
        self.assertEqual(saved, {})

    def test_the_rows_section_stores_what_it_shows_only_when_picked(self):
        saved = stored_prefs(changed_prefs(None, "jukebox", "shelf", "playlists"))
        self.assertEqual(saved, {"shelf": {"jukebox": "playlists"}})
        self.assertEqual(stored_prefs(changed_prefs(saved, "jukebox", "shelf", "added")), {})
        self.assertEqual(stored_prefs(changed_prefs(None, "steam", "shelf", "most")), {})
        with self.assertRaises(ValueError):
            changed_prefs(None, "steam", "shelf", "added")

    def test_recently_added_on_and_rows_stay_the_older_settings(self):
        saved = stored_prefs(changed_prefs(None, "library", "list.added.rows", 3))
        self.assertEqual(saved, {"rows": {"library_added": 3}})
        saved = stored_prefs(changed_prefs(saved, "library", "list.added.on", False))
        self.assertEqual(saved, {"added_off": ["library"], "rows": {"library_added": 3}})

    def test_unknown_presentation_and_list_settings_are_refused(self):
        for card, part, value in (("steam", "pres", "added"), ("feed", "pres", "now"),
                                  ("steam", "list.added.on", True), ("theater", "list.now.view", "grid"),
                                  ("theater", "list.now.rows", 6), ("theater", "list.now.rows", True),
                                  ("theater", "list.now.on", 1), ("theater", "list.now", True),
                                  ("theater", "list.now.on.x", True), ("theater", "list.added.rows", 0)):
            with self.subTest(card=card, part=part, value=value), self.assertRaises(ValueError):
                changed_prefs(None, card, part, value)
        self.assertEqual(public_prefs({"pres": {"theater": "nope"}, "lists": {"theater": {"now": {"rows": 9}}}}),
                         public_prefs(None))

    def test_hide_show_and_rows(self):
        saved = stored_prefs(changed_prefs(None, "theater", "card", False))
        saved = stored_prefs(changed_prefs(saved, "jukebox", "added_rows", 5))
        saved = stored_prefs(changed_prefs(saved, "library", "added", False))
        self.assertEqual(saved, {"hidden": ["theater"], "added_off": ["library"], "rows": {"jukebox_added": 5}})
        self.assertEqual(stored_prefs(changed_prefs(saved, "theater", "card", True))["rows"], {"jukebox_added": 5})

    def test_no_rows_hides_the_section_and_a_count_brings_it_back(self):
        saved = stored_prefs(changed_prefs(None, "jukebox", "added_rows", 3))
        saved = stored_prefs(changed_prefs(saved, "jukebox", "added_rows", 0))
        self.assertEqual(saved, {"added_off": ["jukebox"], "rows": {"jukebox_added": 3}})
        self.assertEqual(stored_prefs(changed_prefs(saved, "jukebox", "added_rows", 2)),
                         {"rows": {"jukebox_added": 2}})

    def test_documents_rows_are_stored_only_once_chosen(self):
        self.assertNotIn("documents", public_prefs(None)["rows"])
        saved = stored_prefs(changed_prefs(None, "documents", "rows", 1))
        self.assertEqual(saved, {"rows": {"documents": 1}})
        saved = stored_prefs(changed_prefs(saved, "jukebox", "added_rows", 3))
        self.assertEqual(saved["rows"], {"documents": 1, "jukebox_added": 3})
        for part, value in (("rows", 0), ("rows", 6), ("rows", True), ("added_rows", 2)):
            with self.subTest(part=part, value=value), self.assertRaises(ValueError):
                changed_prefs(saved, "documents", part, value)

    def test_documents_view_is_stored_only_as_a_beehive(self):
        saved = stored_prefs(changed_prefs(None, "documents", "view", "beehive"))
        self.assertEqual(saved, {"docs_view": "beehive"})
        self.assertEqual(public_prefs(saved)["docs_view"], "beehive")
        self.assertEqual(stored_prefs(changed_prefs(saved, "documents", "view", "rows")), {})
        for card, value in (("documents", "grid"), ("jukebox", "beehive")):
            with self.subTest(card=card, value=value), self.assertRaises(ValueError):
                changed_prefs(None, card, "view", value)

    def test_feed_rows_are_three_six_nine_or_twelve_and_stored_once_chosen(self):
        self.assertNotIn("feed", public_prefs(None)["rows"])
        saved = stored_prefs(changed_prefs(None, "feed", "rows", 12))
        self.assertEqual(saved, {"rows": {"feed": 12}})
        saved = stored_prefs(changed_prefs(saved, "documents", "rows", 2))
        self.assertEqual(saved["rows"], {"documents": 2, "feed": 12})
        for value in (0, 1, 5, 10, 13, True, "6"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                changed_prefs(saved, "feed", "rows", value)
        self.assertNotIn("feed", public_prefs({"rows": {"feed": 7}})["rows"])

    def test_smart_home_pins_are_zones_and_devices_once_each(self):
        self.assertEqual(public_prefs(None)["pins"], [])
        pins = ["zone:Office", "device:tapo:1::2", "zone:Office"]
        saved = stored_prefs(changed_prefs(None, "smarthome", "pins", pins))
        self.assertEqual(saved, {"pins": ["zone:Office", "device:tapo:1::2"]})
        self.assertEqual(stored_prefs(changed_prefs(saved, "smarthome", "pins", [])), {})
        for card, value in (("smarthome", "zone:Office"), ("smarthome", ["camera:1"]), ("smarthome", ["zone: "]),
                            ("smarthome", ["device:" + "x" * 200]), ("smarthome", ["zone:a"] * 101), ("weather", [])):
            with self.subTest(card=card, value=str(value)[:40]), self.assertRaises(ValueError):
                changed_prefs(saved, card, "pins", value)

    def test_weather_words_are_off_until_chosen(self):
        self.assertFalse(public_prefs(None)["fuzzy"])
        saved = stored_prefs(changed_prefs(None, "weather", "fuzzy", True))
        self.assertEqual(saved, {"fuzzy": True})
        self.assertEqual(stored_prefs(changed_prefs(saved, "weather", "fuzzy", False)), {})
        for card, value in (("weather", "yes"), ("feed", True)):
            with self.subTest(card=card), self.assertRaises(ValueError):
                changed_prefs(None, card, "fuzzy", value)

    def test_weather_zones_show_until_turned_off(self):
        self.assertEqual(public_prefs(None)["zones_off"], [])
        saved = stored_prefs(changed_prefs(None, "weather", "zones_off", ["Garage", " Kitchen ", "Garage"]))
        self.assertEqual(saved, {"zones_off": ["Garage", "Kitchen"]})
        self.assertEqual(stored_prefs(changed_prefs(saved, "weather", "zones_off", [])), {})
        self.assertEqual(public_prefs({"zones_off": "Garage"})["zones_off"], [])
        for card, value in (("weather", "Garage"), ("weather", [1]), ("weather", ["x" * 81]), ("feed", ["Garage"])):
            with self.subTest(card=card, value=value), self.assertRaises(ValueError):
                changed_prefs(None, card, "zones_off", value)

    def test_only_real_settings_are_accepted(self):
        for card, part, value in (
            ("weather", "card", False), ("scenes", "now", False), ("arcade", "now_rows", 2), ("jukebox", "now_rows", 2),
            ("jukebox", "added_rows", -1), ("jukebox", "added_rows", 6), ("jukebox", "added_rows", "2"),
            ("jukebox", "added_rows", True), ("arcade", "card", "no"), ("arcade", "size", 1),
        ):
            with self.subTest(card=card, part=part, value=value), self.assertRaises(ValueError):
                changed_prefs(None, card, part, value)

    def test_a_damaged_record_reads_as_the_default(self):
        self.assertEqual(public_prefs({"hidden": "feed", "rows": {"jukebox_now": 99}}), public_prefs(None))


class DashboardHomeRouteTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.security, self.app = make(temp.name)
        self.security.set_dashboard_login("owner@example.com", PASSWORD)
        self.security.add_dashboard_user("kid@example.com", PASSWORD)

    def post(self, client, card="feed", part="card", value=False):
        return client.post("/api/security/my-dashboard", json={"card": card, "part": part, "value": value},
                           headers=SAME)

    def test_a_plain_user_changes_only_their_own_home(self):
        kid = sign_in(self.security, self.app, "kid@example.com")
        self.assertEqual(self.post(kid).get_json()["prefs"]["hidden"], ["feed"])
        users = self.security.state["dashboard_users"]
        self.assertEqual(users["kid@example.com"]["dashboard_home"], {"hidden": ["feed"]})
        self.assertNotIn("dashboard_home", users["owner@example.com"])

    def test_the_choice_is_written_only_when_it_changes(self):
        kid = sign_in(self.security, self.app, "kid@example.com")
        self.post(kid)
        saves = []
        original = self.security._save_state
        self.security._save_state = lambda *a, **k: (saves.append(1), original(*a, **k))[1]
        self.post(kid)
        self.assertEqual(saves, [])

    def test_bad_and_signed_out_requests_are_refused(self):
        kid = sign_in(self.security, self.app, "kid@example.com")
        self.assertEqual(self.post(kid, card="weather").status_code, 400)
        self.assertNotIn("dashboard_home", self.security.state["dashboard_users"]["kid@example.com"])
        self.assertIn(self.post(self.app.test_client()).status_code, (401, 403))


if __name__ == "__main__":
    unittest.main()
