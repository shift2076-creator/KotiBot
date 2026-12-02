import importlib.util
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / 'deploy'
spec = importlib.util.spec_from_file_location('rename_containers', ROOT / 'stack/rename_containers.py')
rename = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rename)

COMPOSE = """services:
  arcade:
    image: retro
    container_name: pivault-arcade
  paperless-db:
    container_name: pivault-paperless-db
  paperless-broker:
    container_name: pivault-paperless-broker
  paperless:
    image: paperless
    container_name: pivault-paperless
    depends_on:
    - paperless-db
  vaultwarden:
    container_name: pivault-vaultwarden
  vault-https:
    image: caddy
    container_name: pivault-https
    depends_on:
    - vaultwarden
  pivault-users:
    image: pivault-users:caa0c507be874686
    container_name: pivault-users
    labels:
      org.pivault.managed: users-installer
  kotibot:
    container_name: kotibot
    depends_on:
    - pivault-users
"""

CADDY = """https://kotibot.lan {
    reverse_proxy pivault-users:8000 {
        header_up X
    }
}
https://192.168.4.90:8000 {
    reverse_proxy pivault-arcade:8000
}
https://192.168.4.90:8085 {
    reverse_proxy pivault-paperless:8000
}
https://music.kotibot.lan {
    reverse_proxy navidrome:4533
}
"""


class RenameContainersTests(unittest.TestCase):
    def test_container_names_lose_the_prefix_and_caddy_and_the_portal_take_their_service_names(self):
        new = rename.update_compose(COMPOSE)
        for name in ('arcade', 'paperless-db', 'paperless-broker', 'paperless', 'vaultwarden', 'caddy', 'kotibot-users'):
            self.assertIn('    container_name: %s\n' % name, new)
        self.assertIn('\n  caddy:\n', new)
        self.assertIn('\n  kotibot-users:\n', new)
        self.assertNotIn('vault-https', new)
        self.assertIn('    - kotibot-users\n', new)

    def test_image_names_labels_and_other_services_are_untouched(self):
        new = rename.update_compose(COMPOSE)
        self.assertIn('    image: pivault-users:caa0c507be874686\n', new)
        self.assertIn('      org.pivault.managed: users-installer\n', new)
        self.assertIn('    container_name: kotibot\n', new)
        self.assertEqual(rename.leftovers(new, ''), [])

    def test_caddy_dials_the_new_names(self):
        new = rename.update_caddyfile(CADDY)
        self.assertIn('reverse_proxy kotibot-users:8000 {', new)
        self.assertIn('reverse_proxy arcade:8000\n', new)
        self.assertIn('reverse_proxy paperless:8000\n', new)
        self.assertIn('reverse_proxy navidrome:4533\n', new)
        self.assertNotIn('pivault-', new)

    def test_running_it_twice_changes_nothing_more(self):
        once = rename.update_compose(COMPOSE)
        self.assertEqual(rename.update_compose(once), once)
        caddy = rename.update_caddyfile(CADDY)
        self.assertEqual(rename.update_caddyfile(caddy), caddy)

    def test_the_script_rewrites_both_files_and_reports_leftovers(self):
        with tempfile.TemporaryDirectory() as folder:
            compose = Path(folder, 'docker-compose.yml')
            caddy = Path(folder, 'Caddyfile')
            compose.write_text(COMPOSE + '    environment:\n      X: pivault-https\n')
            caddy.write_text(CADDY)
            rename.main(['rename_containers.py', str(compose), str(caddy)])
            self.assertIn('container_name: kotibot-users', compose.read_text())
            self.assertNotIn('pivault-arcade', caddy.read_text())

    def test_the_repo_compose_copy_already_uses_the_new_names(self):
        text = (ROOT / 'stack/docker-compose.yml').read_text()
        self.assertEqual(rename.update_compose(text), text)
        self.assertEqual(rename.leftovers(text, ''), [])


if __name__ == '__main__':
    unittest.main()
