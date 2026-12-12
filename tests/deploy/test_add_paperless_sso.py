import contextlib
import importlib.util
import io
import json
import stat
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("add_paperless_sso", ROOT / "deploy/stack/paperless/add_paperless_sso.py")
sso = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sso)

COMPOSE = ("services:\n  paperless:\n    image: p\n    env_file:\n    - /a/paperless.env\n    ports:\n    - 1:1\n"
           "  other:\n    image: o\n    env_file:\n    - /a/other.env\n")


class AddPaperlessSsoTests(unittest.TestCase):
    def run_script(self, compose, env, client="abc-123", secret="s3cretValue"):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            sso.main(["x", str(compose), str(env)], ask=lambda _: client, ask_secret=lambda _: secret)
        return output.getvalue()

    def test_changes_only_paperless_once_and_keeps_the_secret_private(self):
        with tempfile.TemporaryDirectory() as folder:
            compose, env = Path(folder, "docker-compose.yml"), Path(folder, "sso.env")
            compose.write_text(COMPOSE)
            output = self.run_script(compose, env)
            first = compose.read_text()
            self.run_script(compose, env)
            self.assertEqual(compose.read_text(), first)
            services = yaml.safe_load(first)["services"]
            self.assertEqual(services["paperless"]["env_file"],
                             ["/a/paperless.env", {"path": sso.ENV_PATH, "required": False}])
            self.assertEqual(services["paperless"]["extra_hosts"], [sso.HOST])
            self.assertEqual(services["other"], {"image": "o", "env_file": ["/a/other.env"]})
            self.assertEqual(stat.S_IMODE(env.stat().st_mode), 0o600)
            self.assertNotIn("s3cretValue", output)
            self.assertNotIn("s3cretValue", first)
            line = env.read_text().splitlines()[2]
            app = json.loads(line.split("=", 1)[1].strip("'"))["openid_connect"]["APPS"][0]
            self.assertEqual((app["client_id"], app["secret"]), ("abc-123", "s3cretValue"))

    def test_bad_values_change_nothing(self):
        with tempfile.TemporaryDirectory() as folder:
            compose, env = Path(folder, "docker-compose.yml"), Path(folder, "sso.env")
            compose.write_text(COMPOSE)
            for bad in ("", "two words", "it's"):
                with self.assertRaises(SystemExit):
                    self.run_script(compose, env, secret=bad)
            self.assertEqual(compose.read_text(), COMPOSE)
            self.assertFalse(env.exists())

    def test_the_repo_compose_file_is_already_set_up(self):
        text = (ROOT / "deploy/stack/docker-compose.yml").read_text()
        self.assertEqual(sso.add_to_service(text), text)


if __name__ == "__main__":
    unittest.main()
