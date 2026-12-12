import re
import unittest
from pathlib import Path

DOCKERFILE = Path(__file__).resolve().parents[2] / 'deploy/stack/caddy/Dockerfile'


class CaddyDockerfileTests(unittest.TestCase):
    def test_builder_and_runtime_use_the_same_exact_caddy_version(self):
        tags = re.findall(r'^FROM caddy:(\S+)', DOCKERFILE.read_text(), re.MULTILINE)
        self.assertEqual(len(tags), 2)
        version = tags[1].removesuffix('-alpine')
        self.assertRegex(version, r'^\d+\.\d+\.\d+$')
        self.assertEqual(tags[0], f'{version}-builder-alpine')

    def test_every_module_is_pinned_to_a_release(self):
        modules = re.findall(r'--with (\S+)', DOCKERFILE.read_text())
        self.assertTrue(modules)
        for module in modules:
            self.assertRegex(module, r'@v\d+\.\d+\.\d+$')

    def test_compose_runs_the_image_this_file_builds_and_passes_the_token_file(self):
        text = DOCKERFILE.read_text()
        caddy = re.search(r'^FROM caddy:([\d.]+)-alpine$', text, re.MULTILINE).group(1)
        module = re.search(r'caddy-dns/cloudflare@v([\d.]+)', text).group(1)
        compose = (DOCKERFILE.parents[1] / 'docker-compose.yml').read_text()
        self.assertIn(f'    image: kotibot-caddy:{caddy}-cf{module}\n'
                      '    env_file:\n    - /srv/pi-server/config/caddy-dns.env\n', compose)
