from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from flask import Flask

from subsystems.security.kotibot_security import (
    KotiBotSecurity,
    SecurityConfig,
)
from subsystems.security.security_routes import register_security_routes


class DashboardSessionManagementTests(unittest.TestCase):
    BASE_URL = "https://kotibot.example"
    USER_A = "session-a@example.com"
    PASSWORD_A = "StrongPass1!"
    USER_B = "session-b@example.com"
    PASSWORD_B = "OtherPass2!"
    ANDROID_WEBVIEW_UA = (
        "Mozilla/5.0 (Linux; Android 14; TestPhone Build/TEST; wv) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 "
        "Chrome/126.0.0.0 Mobile Safari/537.36"
    )
    FIREFOX_UA = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:128.0) "
        "Gecko/20100101 Firefox/128.0"
    )

    def setUp(self):
        self.temp_dir = TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)

        self.app = Flask(__name__)
        self.app.config["TESTING"] = True

        self.security = KotiBotSecurity(
            SecurityConfig(
                base_dir=Path(self.temp_dir.name),
                allowed_origins=(("https", "kotibot.example", 443),),
                trusted_hosts=("kotibot.example",),
            )
        )
        self.security.set_dashboard_login(
            self.USER_A,
            self.PASSWORD_A,
        )
        self.security.add_dashboard_user(
            self.USER_B,
            self.PASSWORD_B,
        )
        self.security.init_app(self.app)
        register_security_routes(
            self.app,
            {"security": self.security},
        )

        @self.app.get("/")
        def dashboard():
            return "ok"

    def _client(self):
        return self.app.test_client()

    def _login(
        self,
        client,
        email=None,
        password=None,
        *,
        remote_addr="192.0.2.44",
        user_agent=None,
    ):
        response = client.post(
            "/login",
            base_url=self.BASE_URL,
            data={
                "email": email or self.USER_A,
                "password": password or self.PASSWORD_A,
            },
            headers={
                "Origin": self.BASE_URL,
                "User-Agent": user_agent or self.ANDROID_WEBVIEW_UA,
            },
            environ_overrides={
                "REMOTE_ADDR": remote_addr,
            },
            follow_redirects=False,
        )
        self.assertEqual(response.status_code, 303)
        return response

    def _delete(self, client, payload, origin=None):
        return client.delete(
            "/api/security/dashboard-sessions",
            base_url=self.BASE_URL,
            json=payload,
            headers={
                "Origin": origin or self.BASE_URL,
            },
        )

    def _sessions(self, client, **kwargs):
        response = client.get(
            "/api/security/dashboard-sessions",
            base_url=self.BASE_URL,
            **kwargs,
        )
        self.assertEqual(response.status_code, 200)
        return response.get_json()["dashboard_sessions"]

    def test_a_user_account_sees_and_signs_out_only_its_own_sessions(self):
        admin = self._client()
        self._login(admin)
        member = self._client()
        self._login(member, self.USER_B, self.PASSWORD_B, remote_addr="192.0.2.45")
        member_other = self._client()
        self._login(member_other, self.USER_B, self.PASSWORD_B, remote_addr="192.0.2.46")

        listed = self._sessions(member)
        self.assertEqual({s["username"] for s in listed}, {self.USER_B})
        admin_rows = self._sessions(admin)
        self.assertEqual(len(admin_rows), 3)
        admin_ref = next(s["session_ref"] for s in admin_rows if s["current"])

        response = self._delete(member, {"session_ref": admin_ref})
        self.assertEqual(response.status_code, 404)

        response = self._delete(member, {"scope": "others"})
        self.assertEqual(response.get_json()["revoked_count"], 1)
        self.assertEqual(len(self._sessions(admin)), 2)

    def test_a_user_account_cannot_touch_the_session_credential(self):
        member = self._client()
        self._login(member, self.USER_B, self.PASSWORD_B)

        for step in ("rotate", "rollback", "finalize"):
            response = member.post(
                f"/api/security/dashboard-session-credential/{step}",
                base_url=self.BASE_URL,
                json={"confirmation": f"{step}-dashboard-session-credential"},
                headers={"Origin": self.BASE_URL},
            )
            self.assertEqual(response.status_code, 403, step)
            self.assertEqual(response.get_json()["error"], "admin_required", step)

    def test_the_credential_controls_are_hidden_from_user_accounts(self):
        root = Path(__file__).resolve().parents[3]
        render = (root / "static/js/dashboard-render.js").read_text(encoding="utf-8")
        wrapper = '<div data-dashboard-admin-only class="settings-server-section">'
        self.assertLess(render.index(wrapper), render.index('id="dashboardRotateSessionCredential"'))
        css = (root / "static/css/modals.css").read_text(encoding="utf-8")
        self.assertIn(".settings-server-section[hidden] {\n  display: none;", css)

    def test_page_loads_do_not_rewrite_state_until_expiry_needs_extending(self):
        from unittest import mock
        from subsystems.security import kotibot_security as module

        client = self._client()
        self._login(client)
        headers = {"User-Agent": self.ANDROID_WEBVIEW_UA}
        real_now = module._now()

        with mock.patch.object(self.security, "_save_state") as save:
            with mock.patch.object(module, "_now", return_value=real_now + 60):
                for _ in range(3):
                    response = client.get(
                        "/",
                        base_url=self.BASE_URL,
                        headers=headers,
                        environ_overrides={"REMOTE_ADDR": "192.0.2.44"},
                    )
                    self.assertEqual(response.status_code, 200)

            save.assert_not_called()
            seen = self.security._session_seen
            self.assertEqual({v["last_seen_at"] for v in seen.values()}, {real_now + 60})

            later = real_now + module.SESSION_PERSIST_SECONDS + 60
            with mock.patch.object(module, "_now", return_value=later):
                client.get(
                    "/",
                    base_url=self.BASE_URL,
                    headers=headers,
                    environ_overrides={"REMOTE_ADDR": "192.0.2.44"},
                )

            save.assert_called_once()

    def test_changed_client_details_are_persisted_immediately(self):
        from unittest import mock

        client = self._client()
        self._login(client)

        with mock.patch.object(self.security, "_save_state") as save:
            client.get(
                "/",
                base_url=self.BASE_URL,
                headers={"User-Agent": self.FIREFOX_UA},
                environ_overrides={"REMOTE_ADDR": "192.0.2.99"},
            )

        save.assert_called_once()

    def test_delete_endpoint_fails_closed_without_dashboard_session(self):
        response = self._delete(
            self._client(),
            {"scope": "others"},
        )
        self.assertEqual(response.status_code, 401)

    def test_bulk_revoke_preserves_current_and_revokes_every_other_user_session(self):
        current = self._client()
        same_user_peer = self._client()
        other_user = self._client()

        self._login(current)
        self._login(same_user_peer, remote_addr="192.0.2.45")
        self._login(
            other_user,
            self.USER_B,
            self.PASSWORD_B,
            remote_addr="192.0.2.46",
        )

        self.assertEqual(len(self._sessions(current)), 3)

        response = self._delete(
            current,
            {"scope": "others"},
        )
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertTrue(data["ok"])
        self.assertEqual(data["revoked_count"], 2)

        remaining = self._sessions(current)
        self.assertEqual(len(remaining), 1)
        self.assertTrue(remaining[0]["current"])
        self.assertEqual(remaining[0]["username"], self.USER_A)

        self.assertEqual(
            same_user_peer.get(
                "/api/security/status",
                base_url=self.BASE_URL,
            ).status_code,
            401,
        )
        self.assertEqual(
            other_user.get(
                "/api/security/status",
                base_url=self.BASE_URL,
            ).status_code,
            401,
        )

    def test_individual_revoke_uses_opaque_ref_and_preserves_current(self):
        current = self._client()
        peer = self._client()

        self._login(current)
        self._login(peer, remote_addr="192.0.2.55")

        sessions = self._sessions(current)
        current_row = next(item for item in sessions if item["current"])
        peer_row = next(item for item in sessions if not item["current"])

        self.assertTrue(current_row["session_ref"])
        self.assertTrue(peer_row["session_ref"])

        state_text = self.security.config.state_file.read_text(
            encoding="utf-8"
        )
        self.assertNotIn(current_row["session_ref"], state_text)
        self.assertNotIn(peer_row["session_ref"], state_text)

        for forbidden in (
            "session_id",
            "session_key",
            "token",
            "cookie",
            "signature",
            "user_agent",
            "password",
        ):
            self.assertNotIn(forbidden, peer_row)

        response = self._delete(
            current,
            {"session_ref": peer_row["session_ref"]},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["revoked_count"], 1)
        self.assertEqual(len(self._sessions(current)), 1)
        self.assertEqual(
            peer.get(
                "/api/security/status",
                base_url=self.BASE_URL,
            ).status_code,
            401,
        )

    def test_individual_revoke_refuses_current_session(self):
        current = self._client()
        self._login(current)

        current_row = next(
            item
            for item in self._sessions(current)
            if item["current"]
        )

        response = self._delete(
            current,
            {"session_ref": current_row["session_ref"]},
        )
        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            response.get_json()["error"],
            "current_session_requires_logout",
        )
        self.assertEqual(
            current.get(
                "/api/security/status",
                base_url=self.BASE_URL,
            ).status_code,
            200,
        )

    def test_cross_origin_bulk_revoke_is_blocked(self):
        current = self._client()
        peer = self._client()
        self._login(current)
        self._login(peer, remote_addr="192.0.2.66")

        response = self._delete(
            current,
            {"scope": "others"},
            origin="https://attacker.example",
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(len(self._sessions(current)), 2)

    def test_session_listing_refreshes_current_response_without_state_write(self):
        current = self._client()
        self._login(
            current,
            remote_addr="192.0.2.44",
            user_agent=self.ANDROID_WEBVIEW_UA,
        )

        before = self.security.config.state_file.read_bytes()

        sessions = self._sessions(
            current,
            headers={"User-Agent": self.FIREFOX_UA},
            environ_overrides={"REMOTE_ADDR": "192.0.2.77"},
        )

        after = self.security.config.state_file.read_bytes()
        self.assertEqual(before, after)

        current_row = next(item for item in sessions if item["current"])
        self.assertEqual(current_row["created_ip"], "192.0.2.44")
        self.assertEqual(current_row["last_seen_ip"], "192.0.2.77")
        self.assertEqual(current_row["browser"], "Firefox")
        self.assertEqual(current_row["os"], "Windows")
        self.assertEqual(current_row["device"], "desktop")
        self.assertEqual(current_row["client_kind"], "browser")


if __name__ == "__main__":
    unittest.main()
