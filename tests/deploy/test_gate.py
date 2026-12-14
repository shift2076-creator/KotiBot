import ipaddress
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'deploy/installer'))
import configuration as config
import gate

LIVE = (ROOT / 'tests/deploy/fixtures/live-caddyfile-20261120.txt').read_text()
HAND = ('\nhttps://music.kotibot.lan {\n    tls internal\n    encode zstd gzip\n    redir / /music/ 302\n'
        '    reverse_proxy http://navidrome:4533\n}\n')
HEADER = 'X-Gate-test'


def caddy():
    return config.apps_caddyfile(LIVE if 'music.kotibot.lan' in LIVE else LIVE + HAND)


def document():
    return {'services': {
        'caddy': {}, 'navidrome': {'environment': ['ND_BASEURL=/music']}, 'calibre-web': {},
        'kotibot': {'environment': {'KOTIBOT_TRUSTED_HOSTS': '192.0.2.1,kotibot.lan'}}}}


class CaddyTests(unittest.TestCase):
    def test_names_move_into_the_gate_block_once(self):
        output = gate.caddy_gate(caddy(), HEADER)
        for name in (gate.MUSIC, gate.LIBRARY):
            self.assertEqual(output.count(f'https://{name} {{'), 1)
        self.assertNotIn(', https://library.kotibot.lan', output)
        self.assertIn('copy_headers X-Gate-User>X-Gate-test', output)
        self.assertIn('request_header -X-Gate-test', output)
        self.assertEqual(gate.caddy_gate(output, HEADER), output)

    def test_a_later_install_keeps_the_gate_and_does_not_repeat_a_name(self):
        rebuilt = config.apps_caddyfile(gate.caddy_gate(caddy(), HEADER))
        self.assertIn(config.GATE_BEGIN, rebuilt)
        self.assertEqual(rebuilt.count('https://library.kotibot.lan'), 1)

    def test_a_site_with_changes_of_its_own_is_left_alone(self):
        changed = caddy().replace('redir / /music/ 302', 'basic_auth {\n    }')
        with self.assertRaises(gate.GateError):
            gate.caddy_gate(changed, HEADER)


class ComposeTests(unittest.TestCase):
    def test_only_caddy_has_the_trusted_address(self):
        result = gate.compose_gate(document(), 'caddy', HEADER)
        services = result['services']
        self.assertEqual(services['caddy']['networks'][gate.NETWORK], {'ipv4_address': gate.CADDY_IP})
        self.assertIn('default', services['navidrome']['networks'])
        self.assertEqual(services['navidrome']['environment']['ND_EXTAUTH_TRUSTEDSOURCES'], '172.31.250.2/32')
        self.assertEqual(services['navidrome']['environment']['ND_BASEURL'], '/music')
        self.assertEqual(services['kotibot']['environment']['KOTIBOT_TRUSTED_HOSTS'],
                         '192.0.2.1,kotibot.lan,music.kotibot.lan,library.kotibot.lan')
        self.assertEqual(gate.header_name(result), HEADER)
        self.assertEqual(gate.compose_gate(result, 'caddy', HEADER), result)

    def test_docker_cannot_hand_caddys_address_to_an_app(self):
        network = gate.compose_gate(document(), 'caddy', HEADER)['networks'][gate.NETWORK]['ipam']['config'][0]
        subnet, dynamic = (ipaddress.ip_network(network[key]) for key in ('subnet', 'ip_range'))
        self.assertTrue(dynamic.subnet_of(subnet))
        self.assertIn(ipaddress.ip_address(gate.CADDY_IP), subnet)
        self.assertNotIn(ipaddress.ip_address(gate.CADDY_IP), dynamic)

    def test_a_new_header_name_is_long_and_random(self):
        first, second = gate.header_name(document()), gate.header_name(document())
        self.assertNotEqual(first, second)
        self.assertGreaterEqual(len(first), 39)


class InstallTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.compose, self.caddyfile, self.db = (Path(folder.name, n) for n in ('compose', 'Caddyfile', 'app.db'))
        self.compose.write_text('original compose')
        self.caddyfile.write_text(caddy())
        database = sqlite3.connect(self.db)
        database.execute('CREATE TABLE settings (config_allow_reverse_proxy_header_login INTEGER, '
                         'config_reverse_proxy_login_header_name TEXT, config_reverse_proxy_trusted_ips TEXT, '
                         'config_reverse_proxy_use_shared_secret INTEGER)')
        database.execute("INSERT INTO settings VALUES (0, '', '', 0)")
        database.commit()
        database.close()
        self.calls = []

    def install(self, check=lambda: None, up=None, found=None):
        def write(path, content):
            path.write_bytes(content.encode() if isinstance(content, str) else content)

        gate.install(compose=self.compose, caddyfile=self.caddyfile, calibre_db=self.db, caddy_name='caddy',
                     parse=lambda text: found or document(), dump=lambda value: 'gated compose', validate=lambda text: None,
                     write=write, up=up or (lambda name: self.calls.append('up ' + name)),
                     stop=lambda name: self.calls.append('stop ' + name), reload=lambda: self.calls.append('reload'), check=check, say=lambda text: None,
                     clear=lambda: self.calls.append('clear'))

    def settings(self):
        database = sqlite3.connect(self.db)
        try:
            return database.execute('SELECT * FROM settings').fetchone()
        finally:
            database.close()

    def test_turns_the_gate_on(self):
        self.install()
        self.assertEqual(self.calls, ['clear', 'up kotibot', 'up navidrome', 'stop calibre-web', 'up calibre-web',
                                      'up caddy', 'reload'])
        self.assertEqual(self.settings()[0], 1)
        self.assertEqual(self.settings()[2], gate.CADDY_IP)
        self.assertIn(config.GATE_BEGIN, self.caddyfile.read_text())

    def test_a_network_in_use_by_the_gate_is_not_cleared(self):
        self.install(found=gate.compose_gate(document(), 'caddy', HEADER))
        self.assertNotIn('clear', self.calls)

    def test_nothing_else_is_touched_when_kotibot_does_not_answer(self):
        def fail():
            raise gate.GateError('old image')
        before = self.caddyfile.read_text()
        with self.assertRaises(gate.GateError):
            self.install(check=fail)
        self.assertEqual(self.compose.read_text(), 'original compose')
        self.assertEqual(self.caddyfile.read_text(), before)
        self.assertEqual(self.calls, ['clear', 'up kotibot', 'up kotibot'])

    def test_a_later_failure_puts_calibre_back_too(self):
        def up(name):
            self.calls.append('up ' + name)
            if name == 'caddy' and self.calls.count('up caddy') == 1:
                raise gate.GateError('port')
        with self.assertRaises(gate.GateError):
            self.install(up=up)
        self.assertEqual(self.settings()[0], 0)
        self.assertEqual(self.compose.read_text(), 'original compose')


if __name__ == '__main__':
    unittest.main()
