import importlib.util
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


sso = load("installer_sso", "deploy/installer/sso.py")
paperless = load("add_paperless_sso_for_installer", "deploy/stack/paperless/add_paperless_sso.py")

COMPOSE = ("services:\n  pocket-id:\n    image: i\n  paperless:\n    image: p\n    env_file:\n    - /a/paperless.env\n"
           "    environment:\n      PAPERLESS_URL: https://192.0.2.1:8085\n"
           "      PAPERLESS_CSRF_TRUSTED_ORIGINS: \"https://192.0.2.1:8085,https://paperless.example.lan\"\n")


class FakePocketId:
    def __init__(self, refuse=False):
        self.client, self.calls, self.refuse = None, [], refuse

    def __call__(self, method, path, body=None):
        self.calls.append((method, path))
        if path == "/healthz":
            return 204, {}
        if path.endswith("/secrets"):
            return (500, {}) if self.refuse else (201, {"secret": "madeUpSecret123456"})
        if method == "GET":
            return (200, self.client) if self.client else (404, {})
        self.client = body
        return (201 if method == "POST" else 200), body


class InstallerSsoTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.compose, self.env, self.pocket = (Path(folder.name, name) for name in ("c.yml", "sso.env", "pocket-id.env"))
        self.compose.write_text(COMPOSE)
        self.pocket.write_text("ENCRYPTION_KEY=abc\n")
        self.said, self.restarts, self.keys = [], [], []

    def run_setup(self, api, check=lambda: None):
        def connect(key):
            self.keys.append((key, sso.stored_key(self.pocket.read_text())))
            return api
        return sso.setup_paperless(self.compose, self.env, self.pocket, paperless, parse=yaml.safe_load,
                                   restart=self.restarts.append, connect=connect, check=check,
                                   write=lambda path, text: path.write_text(text), say=self.said.append, pause=0)

    def test_registers_paperless_and_removes_the_temporary_key(self):
        api = FakePocketId()
        self.assertTrue(self.run_setup(api))
        self.assertEqual(api.client["id"], "kotibot-paperless")
        self.assertFalse(api.client["isGroupRestricted"])
        self.assertTrue(api.client["pkceEnabled"])
        self.assertEqual(api.client["callbackURLs"], [
            "https://192.0.2.1:8085/accounts/oidc/pocket-id/login/callback/",
            "https://paperless.example.lan/accounts/oidc/pocket-id/login/callback/"])
        self.assertEqual(self.keys[0][0], self.keys[0][1])
        self.assertEqual(self.pocket.read_text(), "ENCRYPTION_KEY=abc\n")
        self.assertEqual(self.restarts, ["pocket-id", "pocket-id", "paperless"])
        self.assertIn("madeUpSecret123456", self.env.read_text())
        self.assertNotIn("madeUpSecret123456", "".join(self.said) + self.compose.read_text())
        self.assertFalse(self.run_setup(api))
        self.assertEqual(len(self.restarts), 3)

    def test_a_refusal_leaves_the_files_as_they_were(self):
        with self.assertRaises(sso.SetupError):
            self.run_setup(FakePocketId(refuse=True))
        self.assertEqual(self.compose.read_text(), COMPOSE)
        self.assertEqual(self.pocket.read_text(), "ENCRYPTION_KEY=abc\n")
        self.assertFalse(self.env.exists())

    def test_a_failed_check_rolls_paperless_back(self):
        def check():
            raise RuntimeError("unreachable")
        with self.assertRaises(RuntimeError):
            self.run_setup(FakePocketId(), check)
        self.assertEqual(self.compose.read_text(), COMPOSE)
        self.assertFalse(self.env.exists())
        self.assertEqual(self.restarts[-1], "paperless")

    def test_the_installer_carries_the_script_it_loads(self):
        build = load("installer_build", "deploy/installer/build.py")
        names = {path.relative_to(ROOT).as_posix() for path in build.payload_files() if path.is_file()}
        self.assertLessEqual({"deploy/installer/sso.py", "deploy/stack/paperless/add_paperless_sso.py"}, names)


if __name__ == "__main__":
    unittest.main()
