import contextlib
import importlib.util
import io
import stat
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("add_pocket_id", ROOT / "deploy/stack/pocket-id/add_pocket_id.py")
add_pocket_id = importlib.util.module_from_spec(spec)
spec.loader.exec_module(add_pocket_id)


class AddPocketIdTests(unittest.TestCase):
    def test_adds_the_service_and_site_once_and_keeps_the_key(self):
        with tempfile.TemporaryDirectory() as folder:
            compose = Path(folder, "docker-compose.yml")
            caddy = Path(folder, "Caddyfile")
            config = Path(folder, "pocket-id")
            compose.write_text("services:\n  caddy:\n    image: caddy\n")
            caddy.write_text("https://kotibot.app {\n}\n")
            inode = caddy.stat().st_ino
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                add_pocket_id.main(["x", str(compose), str(caddy), str(config)])
                key = (config / "pocket-id.env").read_text()
                add_pocket_id.main(["x", str(compose), str(caddy), str(config)])
            self.assertIn("pocket-id", yaml.safe_load(compose.read_text())["services"])
            self.assertEqual(compose.read_text().count("\n  pocket-id:\n"), 1)
            self.assertEqual(caddy.read_text().count("https://id.kotibot.app {"), 1)
            self.assertEqual(caddy.stat().st_ino, inode)
            self.assertEqual((config / "pocket-id.env").read_text(), key)
            self.assertEqual(stat.S_IMODE((config / "pocket-id.env").stat().st_mode), 0o600)
            self.assertNotIn(key.split("=", 1)[1].strip(), output.getvalue())
            self.assertTrue((config / "data").is_dir() and (config / "cache").is_dir())

    def test_the_repo_compose_file_carries_the_same_service(self):
        self.assertIn(add_pocket_id.SERVICE, (ROOT / "deploy/stack/docker-compose.yml").read_text())

    def test_no_port_is_published_and_no_key_is_stored(self):
        self.assertNotIn("ports:", add_pocket_id.SERVICE)
        self.assertNotIn("ENCRYPTION_KEY", add_pocket_id.SERVICE)


if __name__ == "__main__":
    unittest.main()
