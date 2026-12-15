from tempfile import TemporaryDirectory
import unittest

from subsystems.security.security_routes import home_area

from tests.security.access.test_roles import PASSWORD, SAME, make, sign_in


class HomeAreaTests(unittest.TestCase):
    def test_cameras_belong_to_monitor_and_changes_to_controls(self):
        for path in ("/video_feed/cam", "/api/video-file/a.mp4", "/api/tapo/camera-hls/k/i.m3u8",
                     "/api/camera-talk/session"):
            self.assertEqual(home_area("GET", path), "monitor", path)
        for path in ("/api/system-arm", "/api/tapo/d/on", "/api/matter/level", "/api/automations",
                     "/api/client-command"):
            self.assertEqual(home_area("POST", path), "controls", path)
        for method, path in (("GET", "/api/status"), ("GET", "/api/tapo/status"),
                             ("POST", "/api/tapo/refresh"), ("POST", "/api/rss/feeds")):
            self.assertIsNone(home_area(method, path), path)


class ContactsAreaTests(unittest.TestCase):
    def test_contacts_requests_belong_to_the_contacts_area(self):
        for path in ("/api/contacts/search", "/api/contacts/devices", "/api/contacts/import"):
            self.assertEqual(home_area("GET", path), "contacts", path)
        self.assertIsNone(home_area("GET", "/api/contactsfoo"))


class HomeAccessTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.security, self.app = make(temp.name)
        self.security.set_dashboard_login("owner@example.com", PASSWORD)

        @self.app.post("/api/system-arm")
        def arm():
            return {"ok": True}

        @self.app.get("/api/video-file/<name>")
        def video(name):
            return {"ok": True}

    def codes(self, email):
        client = sign_in(self.security, self.app, email)
        return (client.post("/api/system-arm", json={}, headers=SAME).status_code,
                client.get("/api/video-file/a").status_code)

    def test_a_new_user_has_both_off_and_each_can_be_turned_on(self):
        self.security.add_dashboard_user("kid@example.com", PASSWORD)
        self.assertEqual(self.codes("kid@example.com"), (403, 403))
        self.security.set_dashboard_user_services("kid@example.com", {"kotibot_controls": "on"})
        self.assertEqual(self.codes("kid@example.com"), (200, 403))
        self.security.set_dashboard_user_services("kid@example.com", {"kotibot_monitor": "on"})
        self.assertEqual(self.codes("kid@example.com"), (200, 200), "a setting left out stays")

    def test_contacts_follow_the_individual_or_no_access_choice(self):
        @self.app.get("/api/contacts/search")
        def contacts():
            return {"ok": True}

        self.security.add_dashboard_user("kid@example.com", PASSWORD)
        client = sign_in(self.security, self.app, "kid@example.com")
        self.assertEqual(client.get("/api/contacts/search").status_code, 200, "Individual by default")
        self.security.set_dashboard_user_services("kid@example.com", {"contacts": "none"})
        self.assertEqual(client.get("/api/contacts/search").status_code, 403)
        self.security.set_dashboard_user_services("kid@example.com", {"kotibot_controls": "on"})
        self.assertEqual(client.get("/api/contacts/search").status_code, 403, "a setting left out stays")
        self.security.set_dashboard_user_services("kid@example.com", {"contacts": "isolated"})
        self.assertEqual(client.get("/api/contacts/search").status_code, 200)

    def test_admins_and_accounts_from_before_the_setting_keep_both(self):
        self.security.add_dashboard_user("boss@example.com", PASSWORD, "admin")
        self.assertEqual(self.codes("boss@example.com"), (200, 200))
        self.security.add_dashboard_user("old@example.com", PASSWORD)
        del self.security.state["dashboard_users"]["old@example.com"]["service_access"]
        self.assertEqual(self.codes("old@example.com"), (200, 200))
        listed = {row["email"]: row for row in self.security.list_dashboard_users()}
        self.assertEqual(listed["old@example.com"]["service_access"]["kotibot_controls"], "on")
