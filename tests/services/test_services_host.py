import json
import os
from pathlib import Path
import tempfile
import unittest

from subsystems.services import services_host as host

CADDYFILE = '''https://192.168.4.90:8000, https://arcade.kotibot.lan {
    reverse_proxy arcade:8000
}

https://search.kotibot.lan {
    reverse_proxy searxng:8080
}

http://jellyfin.kotibot.lan {
    reverse_proxy jellyfin:8096
}

https://192.168.4.90:8096, https://jellyfin.kotibot.lan {
    reverse_proxy jellyfin:8096
}
'''
COMPOSE = {'services': {'caddy': {'ports': ['192.168.4.90:8000:8000', '192.168.4.90:8096:8096']},
                        'searxng': {'environment': {}}}}


class AddressTests(unittest.TestCase):
    def test_only_services_nothing_else_depends_on_can_move(self):
        for key in ('documents', 'jukebox', 'library', 'passwords', 'photos'):
            with self.assertRaisesRegex(host.Refused, 'address_locked'):
                host.validate_edit({}, key, 'other', 9000)

    def test_names_and_ports_are_checked(self):
        self.assertEqual(host.validate_edit({}, 'arcade', ' Games ', '9000'), ('games', 9000))
        self.assertEqual(host.validate_edit({}, 'search', 'find', 9000), ('find', None))
        for name, port, code in (('a b', 9000, 'bad_name'), ('x\nrespond', 9000, 'bad_name'),
                                 ('vault', 9000, 'name_taken'), ('id', 9000, 'name_taken'),
                                 ('games', 80, 'bad_port'), ('games', '90 00', 'bad_port'),
                                 ('games', 8449, 'port_taken'), ('games', 8096, 'port_taken')):
            with self.assertRaisesRegex(host.Refused, code, msg=(name, port)):
                host.validate_edit({}, 'arcade', name, port)

    def test_a_move_renames_only_its_own_site(self):
        text = host.change_caddyfile(CADDYFILE, ('jellyfin', 8096), ('films', 9096))
        self.assertIn('https://192.168.4.90:9096, https://films.kotibot.lan {', text)
        # Roku's plain HTTP name is not moved.
        self.assertIn('http://jellyfin.kotibot.lan {', text)
        self.assertIn('https://arcade.kotibot.lan', text)
        with self.assertRaisesRegex(host.Refused, 'address_not_found'):
            host.change_caddyfile(CADDYFILE, ('wiki', 8084), ('w', 8084))

    def test_the_installer_puts_chosen_addresses_back(self):
        text = host.apply_overrides(CADDYFILE, {'arcade': {'name': 'games', 'port': 9000}, 'wiki': {'name': 'w'}})
        self.assertIn('https://192.168.4.90:9000, https://games.kotibot.lan {', text)
        self.assertEqual(host.apply_overrides(CADDYFILE, {}), CADDYFILE)


class HostTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        folder = Path(temporary.name)
        self.jobs = folder / 'jobs'
        (self.jobs / '.state').mkdir(parents=True)
        (self.jobs / '.runs').mkdir()
        self.config = folder / 'services.json'
        self.caddyfile = folder / 'Caddyfile'
        self.caddyfile.write_text(CADDYFILE)
        self.compose = folder / 'docker-compose.yml'
        self.compose.write_text(json.dumps(COMPOSE))
        self.calls, self.states, self.answering = [], {'arcade': 'running', 'searxng': 'running'}, True
        self.host = host.Host(self.jobs, self.config, run=self.run_command, parse=json.loads, dump=json.dumps,
                              check=lambda *args, **kwargs: self.answering)

    def run_command(self, args, **kwargs):
        self.calls.append(args)
        if args[1] == 'ps':
            return ''.join(f'{name} {state}\n' for name, state in self.states.items())
        if args[1] in ('start', 'stop'):
            self.states[args[2]] = 'running' if args[1] == 'start' else 'exited'
        if args[1] == 'inspect':
            return json.dumps([{'Config': {'Labels': {
                'com.docker.compose.project.working_dir': str(self.compose.parent),
                'com.docker.compose.project.config_files': self.compose.name,
                'com.docker.compose.project': 'pi', 'com.docker.compose.service': 'caddy'}},
                'Mounts': [{'Destination': '/etc/caddy/Caddyfile', 'Source': str(self.caddyfile)}]}])
        return ''

    def ask(self, **request):
        (self.jobs / host.REQUEST).write_text(json.dumps({'id': 'one', **request}))
        self.host.handle()
        self.assertFalse((self.jobs / host.REQUEST).exists())
        return json.loads((self.jobs / host.STATUS).read_text())

    def test_off_is_told_apart_from_not_running(self):
        status = self.ask(op='off', service='arcade')
        self.assertIn(['docker', 'stop', 'arcade'], self.calls)
        self.assertEqual((status['ok'], status['services']['arcade']['state']), (True, 'off'))
        self.states['searxng'] = 'exited'
        self.assertEqual(self.ask(op='status')['services']['search']['state'], 'down')

    def test_unknown_requests_run_nothing(self):
        for request in ({'op': 'exec', 'service': 'arcade'}, {'op': 'off', 'service': 'caddy'}):
            self.calls.clear()
            self.assertEqual(self.ask(**request)['error'], 'unknown_request')
            self.assertEqual([call[1] for call in self.calls], ['ps'])

    def test_a_linked_request_file_is_not_followed(self):
        secret = self.config.parent / 'secret'
        secret.write_text('{"op": "off", "service": "arcade"}')
        os.symlink(secret, self.jobs / host.REQUEST)
        self.assertIsNone(host.take_request(self.jobs))
        self.assertTrue(secret.exists())
        self.assertFalse(os.path.lexists(self.jobs / host.REQUEST))

    def test_a_move_is_saved_and_recreates_the_web_server(self):
        status = self.ask(op='edit', service='arcade', name='games', port=9000)
        self.assertEqual(status['services']['arcade'], {'state': 'on', 'name': 'games', 'port': 9000})
        self.assertIn('games.kotibot.lan', self.caddyfile.read_text())
        self.assertIn('192.168.4.90:9000:9000', self.compose.read_text())
        self.assertTrue(any(call[-4:] == ['up', '-d', '--no-deps', 'caddy'] for call in self.calls))

    def test_a_silent_new_address_is_undone(self):
        self.answering = False
        status = self.ask(op='edit', service='arcade', name='games', port=9000)
        self.assertEqual(status['error'], 'new_address_silent')
        self.assertEqual(self.caddyfile.read_text(), CADDYFILE)
        self.assertEqual(json.loads(self.compose.read_text()), COMPOSE)
        self.assertFalse(self.config.exists())


if __name__ == '__main__':
    unittest.main()
