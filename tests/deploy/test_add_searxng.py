import importlib.util
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("add_searxng", ROOT / "deploy/stack/searxng/add_searxng.py")
add_searxng = importlib.util.module_from_spec(spec)
spec.loader.exec_module(add_searxng)


class AddSearxngTests(unittest.TestCase):
    def test_adds_the_service_and_site_once_and_keeps_backups(self):
        with tempfile.TemporaryDirectory() as folder:
            compose = Path(folder, "docker-compose.yml")
            caddy = Path(folder, "Caddyfile")
            compose.write_text("services:\n  caddy:\n    image: caddy\n")
            caddy.write_text("https://wiki.kotibot.lan {\n    tls internal\n}\n")
            inode = caddy.stat().st_ino
            for _ in range(2):
                add_searxng.main(["x", str(compose), str(caddy)])
            self.assertEqual(compose.read_text().count("\n  searxng:\n"), 1)
            self.assertIn("  caddy:\n    image: caddy\n", compose.read_text())
            self.assertEqual(caddy.read_text().count("https://search.kotibot.lan {"), 1)
            self.assertIn("https://wiki.kotibot.lan {", caddy.read_text())
            self.assertEqual(caddy.stat().st_ino, inode)
            self.assertEqual(len(list(Path(folder).glob("*.pre-searxng-*"))), 2)

    def test_the_repo_compose_file_carries_the_same_service(self):
        self.assertIn(add_searxng.SERVICE, (ROOT / "deploy/stack/docker-compose.yml").read_text())

    def test_no_port_is_published_and_no_secret_is_stored(self):
        self.assertNotIn("ports:", add_searxng.SERVICE)
        self.assertNotIn("SECRET", add_searxng.SERVICE)


if __name__ == "__main__":
    unittest.main()
