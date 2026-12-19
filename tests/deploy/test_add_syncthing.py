import contextlib
import importlib.util
import io
import os
import stat
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("add_syncthing", ROOT / "deploy/stack/syncthing/add_syncthing.py")
add_syncthing = importlib.util.module_from_spec(spec)
spec.loader.exec_module(add_syncthing)


def run(compose, config, credentials):
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        add_syncthing.main(["x", str(compose), str(config), str(credentials)])
    return output.getvalue()


class AddSyncthingTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        root = Path(self.folder.name)
        self.compose = root / "docker-compose.yml"
        self.config = root / "config"
        self.credentials = root / "credentials"
        self.credentials.mkdir()
        self.compose.write_text("services:\n  caddy:\n    image: caddy\n")

    def test_adds_the_service_once_and_keeps_a_backup_and_the_other_services(self):
        first = run(self.compose, self.config, self.credentials)
        second = run(self.compose, self.config, self.credentials)
        text = self.compose.read_text()
        self.assertEqual(text.count("\n  syncthing:\n"), 1)
        self.assertIn("  caddy:\n    image: caddy\n", text)
        self.assertEqual(len(list(Path(self.folder.name).glob("*.pre-syncthing-*"))), 1)
        self.assertIn("already has Syncthing", second)
        self.assertIn("Syncthing added", first)

    def test_the_key_is_shared_private_and_never_printed_or_put_in_the_compose_file(self):
        output = run(self.compose, self.config, self.credentials)
        env = (self.config / "syncthing.env").read_text()
        shared = (self.credentials / "syncthing-api-key").read_text().strip()
        key = env.split("=", 1)[1].strip()
        self.assertGreaterEqual(len(key), 32)
        self.assertEqual(key, shared)
        for path in (self.config / "syncthing.env", self.credentials / "syncthing-api-key"):
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        self.assertNotIn(key, output)
        self.assertNotIn(key, self.compose.read_text())

    def test_a_second_run_keeps_the_same_key(self):
        run(self.compose, self.config, self.credentials)
        before = (self.credentials / "syncthing-api-key").read_text()
        run(self.compose, self.config, self.credentials)
        self.assertEqual((self.credentials / "syncthing-api-key").read_text(), before)

    def test_one_key_file_alone_stops_the_run_before_changing_anything(self):
        self.config.mkdir()
        (self.config / "syncthing.env").write_text("STGUIAPIKEY=old\n")
        with self.assertRaises(SystemExit):
            run(self.compose, self.config, self.credentials)
        self.assertNotIn("syncthing", self.compose.read_text())

    def test_the_repo_compose_file_carries_the_same_service(self):
        self.assertIn(add_syncthing.SERVICE, (ROOT / "deploy/stack/docker-compose.yml").read_text())

    def test_the_web_page_is_on_the_bridge_only_and_nothing_runs_as_root(self):
        service = add_syncthing.SERVICE
        self.assertIn("- 172.18.0.1:8384:8384\n", service)
        self.assertNotIn("0.0.0.0:8384", service)
        self.assertNotIn("- 8384:8384", service)
        self.assertIn("user: 1000:1000", service)
        self.assertIn("- ALL", service)
        self.assertIn("no-new-privileges:true", service)
        self.assertNotIn("STGUIAPIKEY", service)


if __name__ == "__main__":
    unittest.main()
