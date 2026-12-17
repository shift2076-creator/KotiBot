import base64
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from subsystems.security import portal_accounts as pa
from subsystems.security.kotibot_security import KotiBotSecurity, SecurityConfig

from tests.security.access.test_roles import PASSWORD, SAME, make, sign_in

ROOT = Path(__file__).resolve().parents[3]


def django_hash(password, salt="portalsalt", iterations=1000):
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), iterations)
    return f"pbkdf2_sha256${iterations}${salt}${base64.b64encode(digest).decode()}"


def row(email="wife@example.com", **extra):
    base = {"email": email, "display_name": "Wife", "role": "user", "is_active": True,
            "password_hash": django_hash("Portal-Pass-123"), "service_access": {"music": "isolated"},
            "vault_user_id": "abc"}
    base.update(extra)
    return base


class PortalHashTests(unittest.TestCase):
    def test_the_portals_django_hash_verifies(self):
        encoded = django_hash("Portal-Pass-123")
        self.assertTrue(pa.verify_django_pbkdf2("Portal-Pass-123", encoded))
        self.assertFalse(pa.verify_django_pbkdf2("wrong", encoded))

    def test_malformed_or_hostile_hashes_never_verify(self):
        for bad in ("", "pbkdf2_sha256$x$y$z", "pbkdf2_sha256$99999999999$s$h",
                    "pbkdf2_sha256$0$s$h", "md5$1$s$h", "pbkdf2_sha256$10$$h"):
            self.assertFalse(pa.verify_django_pbkdf2("x", bad), bad)


class ServiceAccessTests(unittest.TestCase):
    def test_defaults_match_the_portals_add_user(self):
        access = pa.normalize_access({})
        self.assertEqual({k: v for k, v in access.items() if v == "shared"},
                         {"books": "shared", "games": "shared", "videos": "shared", "wiki": "shared"})
        self.assertEqual(access["passwords"], "isolated")
        self.assertEqual((access["kotibot_controls"], access["kotibot_monitor"]), ("off", "off"))
        self.assertEqual(access["documents"], "none")

    def test_each_service_only_offers_what_its_integration_can_do(self):
        self.assertEqual(pa.normalize_access({"music": "isolated", "documents": "isolated",
                                              "passwords": "isolated"})["music"], "isolated")
        for key, mode in (("wiki", "isolated"), ("kotibot_monitor", "shared"), ("videos", "isolated"),
                          ("documents", "shared"), ("passwords", "shared"), ("games", "isolated")):
            with self.assertRaises(ValueError, msg=f"{key} {mode}"):
                pa.normalize_access({key: mode})

    def test_the_retired_radicale_choice_is_ignored_and_never_saved(self):
        access = pa.normalize_access({"music": "isolated", "radicale": "shared"})
        self.assertNotIn("radicale", access)
        self.assertEqual(access["music"], "isolated")

    def test_unknown_services_and_non_objects_are_refused(self):
        for bad in ({"nope": "shared"}, ["music"], "music"):
            with self.assertRaises(ValueError):
                pa.normalize_access(bad)


class ImportTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.security, self.app = make(self.temp.name)
        self.security.set_dashboard_login("owner@example.com", PASSWORD)

    def test_an_imported_person_signs_in_with_their_portal_password_then_is_rehashed(self):
        result = self.security.import_portal_accounts([row()])
        self.assertEqual(result["imported"], ["wife@example.com"])
        record = self.security.state["dashboard_users"]["wife@example.com"]
        self.assertTrue(record["password_hash"].startswith("pbkdf2_sha256$"))
        self.assertTrue(self.security.verify_dashboard_login("wife@example.com", "Portal-Pass-123"))
        self.assertTrue(record["password_hash"].startswith("scrypt:"))
        self.assertTrue(self.security.verify_dashboard_login("wife@example.com", "Portal-Pass-123"))
        self.assertFalse(self.security.verify_dashboard_login("wife@example.com", "nope"))

    def test_roles_status_and_services_come_across_and_survive_a_restart(self):
        self.security.import_portal_accounts([
            row("a@example.com", role="admin"),
            row("b@example.com", is_active=False),
        ])
        again = KotiBotSecurity(SecurityConfig(
            base_dir=Path(self.temp.name), allowed_origins=(("https", "kotibot.example", 443),)))
        self.assertEqual(again.dashboard_user_access("a@example.com"), "admin")
        self.assertEqual(again.dashboard_user_access("b@example.com"), "none")
        self.assertEqual(again.state["dashboard_users"]["a@example.com"]["service_access"]["music"], "isolated")
        self.assertEqual(again.state["dashboard_users"]["a@example.com"]["source"], "portal")

    def test_an_existing_kotibot_account_is_never_overwritten(self):
        before = dict(self.security.state["dashboard_users"]["owner@example.com"])
        result = self.security.import_portal_accounts([row("owner@example.com", role="user")])
        self.assertEqual(result["imported"], [])
        self.assertIn("already", result["skipped"][0]["reason"])
        self.assertEqual(self.security.state["dashboard_users"]["owner@example.com"], before)
        self.assertEqual(self.security.dashboard_user_role("owner@example.com"), "admin")

    def test_bad_rows_are_skipped_with_a_reason_and_good_ones_still_import(self):
        result = self.security.import_portal_accounts([
            row("good@example.com"), row("nohash@example.com", password_hash="plaintext"),
            row("badrole@example.com", role="root"), row("bad@example.com", service_access={"x": "shared"}),
            {"email": "no-at"}, "junk"])
        self.assertEqual(result["imported"], ["good@example.com"])
        self.assertEqual(len(result["skipped"]), 5)

    def test_a_non_list_or_huge_list_is_refused(self):
        for bad in (None, {}, [row()] * 501):
            with self.assertRaises(ValueError):
                self.security.import_portal_accounts(bad)

    def test_the_routes_are_admin_only_and_report_what_happened(self):
        self.security.add_dashboard_user("helper@example.com", PASSWORD)
        user = sign_in(self.security, self.app, "helper@example.com")
        for path, body in (("/api/security/dashboard-users/import", {"accounts": [row()]}),
                           ("/api/security/dashboard-users/services", {"email": "helper@example.com"})):
            self.assertEqual(user.post(path, json=body, headers=SAME).status_code, 403, path)
        admin = sign_in(self.security, self.app, "owner@example.com")
        done = admin.post("/api/security/dashboard-users/import", json={"accounts": [row()]}, headers=SAME)
        self.assertEqual(done.get_json()["imported"], ["wife@example.com"])
        self.assertNotIn("password_hash", done.get_data(as_text=True))

    def test_remembered_invite_choices_are_claimed_once_and_survive_a_restart(self):
        self.security.remember_invite("New@Example.com", {"kotibot_controls": "on", "kotibot_monitor": "off"})
        again = KotiBotSecurity(SecurityConfig(
            base_dir=Path(self.temp.name), allowed_origins=(("https", "kotibot.example", 443),)))
        self.assertEqual(again.claim_invite("new@example.com"), {"kotibot_controls": "on", "kotibot_monitor": "off"})
        self.assertIsNone(again.claim_invite("new@example.com"))
        with self.assertRaises(ValueError):
            self.security.remember_invite("short", {})
        with self.assertRaises(ValueError):
            self.security.remember_invite("a@example.com", {"kotibot_controls": "shared"})

    def test_an_invitation_is_remembered_by_its_code_and_nobody_needs_an_email(self):
        self.security.remember_invite("ab1 2cd", {"kotibot_controls": "on", "kotibot_monitor": "off"})
        self.assertNotIn("AB12CD", str(self.security.state["pending_invites"]))
        self.assertIsNone(self.security.claim_invite("ZZ99ZZ"))
        self.assertEqual(self.security.claim_invite("AB12CD"), {"kotibot_controls": "on", "kotibot_monitor": "off"})
        self.assertIsNone(self.security.claim_invite("AB12CD"))

    def test_a_plain_username_signs_in_as_the_address_made_for_it(self):
        self.security.add_joined_user("sam@kotibot.invalid", "Sam", "user", {}, "", PASSWORD)
        self.assertTrue(self.security.verify_dashboard_login("sam", PASSWORD))
        self.assertTrue(self.security.verify_dashboard_login(" SAM ", PASSWORD))
        self.assertTrue(self.security.verify_dashboard_login("sam@kotibot.invalid", PASSWORD))
        self.assertFalse(self.security.verify_dashboard_login("sam", PASSWORD + "x"))
        self.assertFalse(self.security.verify_dashboard_login("nobody", PASSWORD))

    def test_remembered_choices_that_ran_out_are_not_applied(self):
        self.security.remember_invite("old@example.com", {"kotibot_controls": "on"})
        self.security.state["pending_invites"]["old@example.com"]["at"] -= 7300
        self.assertIsNone(self.security.claim_invite("old@example.com"))

    def test_service_access_can_be_set_and_is_validated(self):
        self.security.add_dashboard_user("helper@example.com", PASSWORD)
        admin = sign_in(self.security, self.app, "owner@example.com")
        ok = admin.post("/api/security/dashboard-users/services",
                        json={"email": "helper@example.com", "service_access": {"music": "shared"}}, headers=SAME)
        self.assertEqual(ok.get_json()["service_access"]["music"], "shared")
        bad = admin.post("/api/security/dashboard-users/services",
                         json={"email": "helper@example.com", "service_access": {"wiki": "isolated"}}, headers=SAME)
        self.assertEqual(bad.status_code, 400)
        missing = admin.post("/api/security/dashboard-users/services",
                             json={"email": "nobody@example.com", "service_access": {}}, headers=SAME)
        self.assertEqual(missing.status_code, 404)


if __name__ == "__main__":
    unittest.main()


class AddWithServicesTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.security, self.app = make(self.temp.name)
        self.security.set_dashboard_login("owner@example.com", PASSWORD)

    def test_a_new_account_gets_the_portal_defaults_when_none_are_chosen(self):
        added = self.security.add_dashboard_user("a@example.com", PASSWORD)
        self.assertEqual(added["service_access"]["books"], "shared")
        self.assertEqual(added["service_access"]["passwords"], "isolated")

    def test_chosen_services_are_stored_and_bad_ones_refuse_the_account(self):
        added = self.security.add_dashboard_user("a@example.com", PASSWORD, "user", {"music": "isolated"})
        self.assertEqual(added["service_access"]["music"], "isolated")
        with self.assertRaises(ValueError):
            self.security.add_dashboard_user("b@example.com", PASSWORD, "user", {"wiki": "isolated"})
        self.assertNotIn("b@example.com", self.security.state["dashboard_users"])

    def test_the_add_route_passes_service_access_through(self):
        admin = sign_in(self.security, self.app, "owner@example.com")
        done = admin.post("/api/security/dashboard-users", headers=SAME,
                          json={"email": "c@example.com", "password": PASSWORD, "service_access": {"music": "shared"}})
        self.assertEqual(done.get_json()["dashboard_user"]["service_access"]["music"], "shared")
