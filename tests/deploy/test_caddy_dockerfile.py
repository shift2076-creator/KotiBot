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
