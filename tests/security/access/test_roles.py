from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from flask import Flask, jsonify

from subsystems.security.kotibot_security import (
    KotiBotSecurity,
    SecurityConfig,
)
from subsystems.security.security_routes import (
    register_security_routes,
    request_policy,
)

PASSWORD = "Str0ng!Passw0rd"
SAME = {"Sec-Fetch-Site": "same-origin", "Origin": "https://kotibot.example"}


from flask.testing import FlaskClient


class _Client(FlaskClient):
    def open(self, *args, **kwargs):
        kwargs.setdefault("base_url", "https://kotibot.example")
        return super().open(*args, **kwargs)


def make(temp_dir):
    security = KotiBotSecurity(SecurityConfig(
        base_dir=Path(temp_dir),
        allowed_origins=(("https", "kotibot.example", 443),),
    ))
    app = Flask(__name__)
    app.config["TESTING"] = True
    app.config["SESSION_COOKIE_SECURE"] = False
    app.test_client_class = _Client
    security.init_app(app)
    register_security_routes(app, {"security": security})

    app.add_url_rule("/", "dashboard", lambda: "ok")

    for path in ("/api/jobs", "/api/pivault/network", "/api/pivault/devices",
                 "/api/bluetooth/status", "/api/restart-server",
                 "/api/status", "/api/pivault/certificate/ca.crt"):
        app.add_url_rule(path, path, lambda: jsonify({"ok": True}),
                         methods=["GET", "POST"])

    return security, app


def sign_in(security, app, email):
    client = app.test_client()
    response = client.post("/login", data={"email": email, "password": PASSWORD},
                           headers=SAME)
    assert response.status_code == 303, response.status_code
    return client


class RolePolicyTests(unittest.TestCase):
    def test_settings_and_account_routes_are_admin(self):
        for path in ("/api/jobs", "/api/jobs/x/enabled", "/api/pivault/network",
                     "/api/pivault/devices", "/api/bluetooth/status",
                     "/api/security/dashboard-users",
                     "/api/security/dashboard-users/access",
                     "/api/restart-server", "/api/provision-client",
                     "/api/security/device-key"):
            self.assertEqual(request_policy("POST", path), "admin", path)

    def test_everyday_routes_and_own_password_stay_available(self):
        for path in ("/api/status", "/api/notifications/recent", "/client-rooms",
                     "/api/pivault/certificate/ca.crt",
                     "/api/security/dashboard-user-password/rotate",
                     "/api/security/dashboard-logout", "/api/security/status"):
            self.assertEqual(request_policy("GET", path), "dashboard", path)

    def test_phone_sync_has_no_sign_in_exemption(self):
        for path in ("/api/pivault/devices/pair", "/api/pivault/devices/x/sync/adaway",
                     "/api/pivault/devices/helper/identify"):
            self.assertEqual(request_policy("POST", path), "admin", path)


class RoleAccountTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.security, self.app = make(self.temp.name)
        self.security.set_dashboard_login("owner@example.com", PASSWORD)

    def test_the_first_account_is_admin_and_new_ones_default_to_user(self):
        self.assertEqual(self.security.dashboard_user_role("owner@example.com"), "admin")
        added = self.security.add_dashboard_user("wife@example.com", PASSWORD)
        self.assertEqual(added["role"], "user")
        self.assertEqual(self.security.dashboard_user_role("wife@example.com"), "user")

    def test_accounts_from_before_roles_are_admin(self):
        record = self.security.state["dashboard_users"]["owner@example.com"]
        record.pop("role")
        self.assertEqual(self.security.dashboard_user_role("owner@example.com"), "admin")

    def test_an_unknown_role_value_is_only_a_user(self):
        self.security.state["dashboard_users"]["owner@example.com"]["role"] = "root"
        self.assertEqual(self.security.dashboard_user_role("owner@example.com"), "user")

    def test_a_bad_role_is_refused(self):
        with self.assertRaises(ValueError):
            self.security.add_dashboard_user("x@example.com", PASSWORD, "superuser")

    def test_a_user_is_refused_every_admin_route_and_an_admin_is_not(self):
        self.security.add_dashboard_user("wife@example.com", PASSWORD)
        admin = sign_in(self.security, self.app, "owner@example.com")
        user = sign_in(self.security, self.app, "wife@example.com")

        for path in ("/api/jobs", "/api/pivault/network", "/api/pivault/devices",
                     "/api/bluetooth/status", "/api/restart-server",
                     "/api/security/dashboard-users"):
            denied = user.get(path)
            self.assertEqual(denied.status_code, 403, path)
            self.assertEqual(denied.get_json()["error"], "admin_required", path)
            self.assertNotEqual(admin.get(path).status_code, 403, path)

        for path in ("/api/status", "/api/pivault/certificate/ca.crt", "/api/security/status"):
            self.assertNotEqual(user.get(path).status_code, 403, path)

    def test_user_changes_are_refused_for_a_user_even_with_the_right_origin(self):
        self.security.add_dashboard_user("wife@example.com", PASSWORD)
        user = sign_in(self.security, self.app, "wife@example.com")

        for path in ("/api/jobs/submit", "/api/security/dashboard-users",
                     "/api/security/dashboard-users/access"):
            response = user.post(path, json={"email": "wife@example.com", "access": "admin"},
                                 headers=SAME)
            self.assertEqual(response.status_code, 403, path)

        self.assertEqual(self.security.dashboard_user_role("wife@example.com"), "user")

    def test_signed_out_requests_are_unauthorised_not_forbidden(self):
        self.assertEqual(self.app.test_client().get("/api/jobs").status_code, 401)

    def test_status_reports_the_role(self):
        self.security.add_dashboard_user("wife@example.com", PASSWORD)
        user = sign_in(self.security, self.app, "wife@example.com")
        self.assertEqual(user.get("/api/security/status").get_json()["dashboard_user_role"], "user")

    def test_a_user_can_rotate_only_their_own_password(self):
        self.security.add_dashboard_user("wife@example.com", PASSWORD)
        user = sign_in(self.security, self.app, "wife@example.com")
        other = user.post("/api/security/dashboard-user-password/rotate",
                          json={"email": "owner@example.com"}, headers=SAME)
        self.assertEqual(other.status_code, 403)
        own = user.post("/api/security/dashboard-user-password/rotate",
                        json={"email": "wife@example.com"}, headers=SAME)
        self.assertNotEqual(own.status_code, 403)


class AccessChangeTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.security, self.app = make(self.temp.name)
        self.security.set_dashboard_login("owner@example.com", PASSWORD)
        self.security.add_dashboard_user("wife@example.com", PASSWORD)

    def test_no_access_blocks_sign_in_and_ends_open_sessions(self):
        user = sign_in(self.security, self.app, "wife@example.com")
        self.assertEqual(user.get("/api/status").status_code, 200)
        self.security.set_dashboard_user_access("wife@example.com", "none")
        self.assertEqual(user.get("/api/status").status_code, 401)
        refused = self.app.test_client().post(
            "/login", data={"email": "wife@example.com", "password": PASSWORD}, headers=SAME)
        self.assertEqual(refused.status_code, 303)
        self.assertIn("login_error", refused.headers["Location"])
        self.assertEqual(self.security.dashboard_user_access("wife@example.com"), "none")

    def test_the_account_stays_on_file_and_can_come_back(self):
        self.security.set_dashboard_user_access("wife@example.com", "none")
        rows = {row["email"]: row for row in self.security.list_dashboard_users()}
        self.assertEqual(rows["wife@example.com"]["access"], "none")
        self.security.set_dashboard_user_access("wife@example.com", "user")
        sign_in(self.security, self.app, "wife@example.com")

    def test_a_promotion_or_demotion_applies_at_once(self):
        user = sign_in(self.security, self.app, "wife@example.com")
        self.security.set_dashboard_user_access("wife@example.com", "admin")
        self.assertEqual(user.get("/api/status").status_code, 401)  # session ended; sign in again
        admin = sign_in(self.security, self.app, "wife@example.com")
        self.assertNotEqual(admin.get("/api/jobs").status_code, 403)

    def test_the_last_admin_cannot_be_demoted_disabled_or_removed(self):
        for access in ("user", "none"):
            with self.assertRaises(ValueError):
                self.security.set_dashboard_user_access("owner@example.com", access)
        with self.assertRaises(ValueError):
            self.security.remove_dashboard_user("owner@example.com")
        self.assertEqual(self.security.dashboard_user_role("owner@example.com"), "admin")

    def test_with_two_admins_one_can_step_down(self):
        self.security.set_dashboard_user_access("wife@example.com", "admin")
        self.security.set_dashboard_user_access("owner@example.com", "user")
        self.assertEqual(self.security.dashboard_user_role("owner@example.com"), "user")

    def test_unknown_account_and_bad_level(self):
        with self.assertRaises(LookupError):
            self.security.set_dashboard_user_access("nobody@example.com", "user")
        with self.assertRaises(ValueError):
            self.security.set_dashboard_user_access("wife@example.com", "owner")

    def test_the_access_route_changes_a_role_for_an_admin_only(self):
        admin = sign_in(self.security, self.app, "owner@example.com")
        response = admin.post("/api/security/dashboard-users/access",
                              json={"email": "wife@example.com", "access": "none"}, headers=SAME)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["access"], "none")
        refused = admin.post("/api/security/dashboard-users/access",
                             json={"email": "owner@example.com", "access": "user"}, headers=SAME)
        self.assertEqual(refused.status_code, 400)


if __name__ == "__main__":
    unittest.main()
