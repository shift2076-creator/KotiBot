from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest

from flask import Flask

from subsystems.security.kotibot_security import (
    KotiBotSecurity,
    SecurityConfig,
)
from subsystems.security.security_routes import register_security_routes


class DashboardNeedsAPersonTests(unittest.TestCase):
    """Only a signed-in person opens the dashboard; a phone never does."""

    def setUp(self):
        temp_dir = TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        self.app = Flask(__name__)
        self.security = KotiBotSecurity(
            SecurityConfig(
                base_dir=Path(temp_dir.name),
                allowed_origins=(("https", "kotibot.example", 443),),
                trusted_hosts=("kotibot.example",),
            )
        )
        self.security.init_app(self.app)
        register_security_routes(self.app, {"security": self.security})

    def test_there_is_no_phone_session_route(self):
        rules = {rule.rule for rule in self.app.url_map.iter_rules()}

        self.assertNotIn("/api/security/keyclient-session", rules)

    def test_a_stored_phone_session_no_longer_signs_in(self):
        issued = self.security.issue_device_key("phone")
        session_id = "stored-phone-session"
        self.security.state.setdefault("dashboard_sessions", {})[
            self.security._session_key(session_id)
        ] = {
            "principal_type": "key_client",
            "device_id": "phone",
            "key_id": issued["keyID"],
            "created_at": int(time.time()),
            "expires_at": int(time.time()) + 3600,
        }
        token = f"{session_id}.{self.security._session_signature(session_id)}"

        self.assertIsNone(self.security._session_from_token(token))


if __name__ == "__main__":
    unittest.main()
