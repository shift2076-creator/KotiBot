import json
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


APPS_COMPOSE = ("services:\n  pocket-id:\n    image: i\n  vaultwarden:\n    image: v\n    restart: unless-stopped\n"
                "  lychee:\n    image: l\n    env_file:\n    - /a/lychee.env\n    depends_on:\n    - db\n"
                "  kotibot:\n    image: k\n    environment:\n      KOTIBOT_ALLOWED_ORIGINS: https://a.test:8449,https://b.test\n"
                "\nnetworks: {}\n")


class AppPocketId(FakePocketId):
    def __init__(self):
        super().__init__()
        self.clients, self.patched = {}, []

    def __call__(self, method, path, body=None):
        if path.startswith("/api/admin/users?"):
            return 200, {"data": [{"id": "u1", "email": "a@example.com", "emailVerified": False},
                                  {"id": "u2", "email": None}], "pagination": {"totalPages": 1}}
        if path.startswith("/api/admin/users/"):
            self.patched.append((method, path, body))
            return 200, {}
        if path == "/healthz":
            return 204, {}
        if path.endswith("/secrets"):
            return 201, {"secret": "secret-" + path.split("/")[-2]}
        if method == "GET":
            return 404, {}
        self.clients[body["id"]] = body
        return 201, body


class AppSsoTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.compose, self.pocket, self.saved = root / "c.yml", root / "pocket-id.env", root / "config.json"
        self.compose.write_text(APPS_COMPOSE)
        self.pocket.write_text("ENCRYPTION_KEY=abc\n")
        self.saved.write_text('{"admin_token": "x", "sso_enabled": false}')
        self.apps = [dict(app, env_path=str(root / (app["service"] + ".env"))) for app in sso.APPS]
        self.apps[0]["saved_settings"] = str(self.saved)
        self.said, self.restarts, self.api, self.owned = [], [], AppPocketId(), []

    def run_setup(self, check=lambda service: None):
        return sso.setup_apps(self.compose, self.pocket, self.apps, parse=yaml.safe_load,
                              restart=self.restarts.append, connect=lambda key: self.api, check=check,
                              write=lambda path, text: path.write_text(text), say=self.said.append, pause=0,
                              own=lambda path, uid: self.owned.append((path, uid)))

    def test_sets_up_each_app_once(self):
        self.assertEqual(self.run_setup(), [])
        services = yaml.safe_load(self.compose.read_text())["services"]
        self.assertEqual(self.api.clients["kotibot-home"]["callbackURLs"], [
            "https://a.test:8449/auth/pocket-id/callback", "https://b.test/auth/pocket-id/callback",
            *sso.GATE_CALLBACKS])
        credential = Path(self.apps[2]["env_path"]).read_text()
        self.assertEqual(credential.count("\n"), 1)
        self.assertEqual(self.owned, [(Path(self.apps[2]["env_path"]), 1000)])
        self.assertNotIn("env_file", services["kotibot"])
        self.assertEqual(services["kotibot"]["extra_hosts"], [sso.HOST])
        for app in self.apps[:2]:
            service = services[app["service"]]
            self.assertIn({"path": app["env_path"], "required": False}, service["env_file"])
            self.assertEqual(service["extra_hosts"], [sso.HOST])
            self.assertIn("secret-" + app["client_id"], Path(app["env_path"]).read_text())
        self.assertEqual(services["lychee"]["env_file"][0], "/a/lychee.env")
        self.assertIn("SSO_SIGNUPS_ALLOWED=false", Path(self.apps[0]["env_path"]).read_text())
        self.assertNotIn("sso_", self.saved.read_text())
        self.assertEqual(self.api.patched, [("PATCH", "/api/admin/users/u1", {"emailVerified": True})])
        self.assertEqual(self.api.clients["kotibot-lychee"]["callbackURLs"], [sso.LYCHEE_CALLBACK])
        self.assertEqual(self.pocket.read_text(), "ENCRYPTION_KEY=abc\n")
        self.assertNotIn("secret-", "".join(self.said) + self.compose.read_text())
        restarted = len(self.restarts)
        self.assertEqual(self.run_setup(), [])
        self.assertEqual(len(self.restarts), restarted)

    def test_one_failing_app_is_put_back_and_the_other_stays(self):
        def check(service):
            if service == "vaultwarden":
                raise RuntimeError("unreachable")
        self.assertEqual(self.run_setup(check), ["Vaultwarden"])
        services = yaml.safe_load(self.compose.read_text())["services"]
        self.assertNotIn("env_file", services["vaultwarden"])
        self.assertIn("extra_hosts", services["lychee"])
        self.assertFalse(Path(self.apps[0]["env_path"]).exists())
        self.assertIn("sso_enabled", self.saved.read_text())


class AdminKeyTests(unittest.TestCase):
    def test_the_portal_gets_a_lasting_key_once(self):
        with tempfile.TemporaryDirectory() as folder:
            compose, env, native = (Path(folder, n) for n in ('compose', 'pocket-id.env', 'native.json'))
            compose.write_text('services')
            env.write_text('A=1\n')
            native.write_text('{"public_urls": {}}')
            restarted, checked = [], []

            def run():
                sso.keep_admin_key(compose, env, native, parse=lambda text: {'services': {'pocket-id': {}}},
                                   restart=restarted.append, write=lambda path, text: path.write_text(text),
                                   check=checked.append, say=lambda text: None)

            run()
            key = sso.stored_key(env.read_text())
            self.assertEqual(json.loads(native.read_text())['pocket_id']['api_key'], key)
            self.assertIn('public_urls', json.loads(native.read_text()))
            run()
            self.assertEqual(restarted, ['pocket-id', 'kotibot-users'])
            self.assertEqual(checked, ['http://pocket-id:1411'] * 2)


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
