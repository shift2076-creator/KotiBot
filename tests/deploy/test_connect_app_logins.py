import importlib.util
import json
from pathlib import Path
import unittest

from tests.security.access import test_app_sign_ins

PATH = Path(__file__).resolve().parents[2] / 'deploy/connect/connect_app_logins.py'
spec = importlib.util.spec_from_file_location('connect_app_logins', PATH)
connect_app_logins = importlib.util.module_from_spec(spec)
spec.loader.exec_module(connect_app_logins)


def item(name, username, password='made-up', *uris, **extra):
    return {'name': name, 'login': {'username': username, 'password': password,
                                    'uris': [{'uri': uri} for uri in uris]}, **extra}


class MatchingTests(unittest.TestCase):
    def setUp(self):
        self.entries = connect_app_logins.logins([
            item('KotiBot', 'a@example.com', 'k', 'https://kotibot.lan'),
            item('Documents', 'alex', 'd', 'https://192.168.4.90:8085', 'https://kotibot.lan:8085'),
            item('Books', 'alex', 'b', 'https://kotibot.lan/library/'),
            item('Listener', 'ear', 'm', 'https://192.168.4.90/music/'),
            item('PiVault Music', 'ear', 'm', 'https://music.kotibot.lan'),
            item('Robot', 'pivault-provisioner-1', 'p', 'https://music.kotibot.lan'),
            item('Org', 'o', 'o', 'https://music.kotibot.lan', organizationId='x'),
            {'name': 'note'},
        ])

    def names(self, app):
        return [entry['name'] for entry in connect_app_logins.matches(self.entries, app)]

    def test_finds_each_app_by_address_and_offers_one_login_once(self):
        self.assertEqual(self.names('jukebox'), ['PiVault Music'])
        self.assertEqual(self.names('documents'), ['Documents'])
        self.assertEqual(self.names('library'), ['Books'])
        self.assertEqual(self.names('arcade'), [])

    def test_only_the_front_address_is_a_kotibot_login(self):
        self.assertEqual([e['name'] for e in connect_app_logins.kotibot_matches(self.entries)], ['KotiBot'])


class ClientWeb(connect_app_logins.Web):
    """The script's calls, answered by the real App Sign-ins routes."""

    def __init__(self, client):
        self.client = client

    def json(self, path, body=None, headers=None):
        reply = self.client.post(path, json=body) if body is not None else self.client.get(path)
        return reply.status_code, reply.json


class ConnectTests(unittest.TestCase):
    setUp, send = test_app_sign_ins.AppSignInTests.setUp, test_app_sign_ins.AppSignInTests.send

    def test_saves_own_then_shared_through_the_real_routes(self):
        entries = connect_app_logins.logins([item('Jukebox', 'ear', 'made-up', 'https://music.kotibot.lan'),
                                             item('Paperless', 'alex', 'made-up', 'https://paperless.kotibot.lan')])
        self.answer = (200, b'{"token": "0123456789abcdef0123"}')
        missing = connect_app_logins.connect(ClientWeb(self.client), entries, None, ask=lambda prompt: '1')
        self.assertEqual(missing, [])
        rows = self.client.get('/api/app-sign-ins').json
        self.assertTrue(all(row['connected'] for row in rows['apps'] + rows['shared']))

    def test_a_shared_login_needs_a_yes(self):
        entries = connect_app_logins.logins([item('Jukebox', 'ear', 'made-up', 'https://music.kotibot.lan')])
        missing = connect_app_logins.connect(ClientWeb(self.client), entries, None, ask=lambda prompt: '0')
        self.assertIn('Jukebox (shared with everyone)', missing)
        self.assertEqual(self.client.get('/api/app-sign-ins').json['shared'][0]['connected'], False)
