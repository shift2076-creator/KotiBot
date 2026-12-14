import base64
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

from flask import Flask

from server_core import app_sign_ins
from subsystems.security import invite_routes
from subsystems.security.security_routes import request_policy

VAULT_JS = Path(__file__).resolve().parents[3] / 'subsystems/accounts/portal/static/portal/vault-crypto.js'


class FakeSecurity:
    role = 'admin'

    def dashboard_session_role(self):
        return self.role

    def audit(self, event, **details):
        pass


class InviteRouteTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        app_sign_ins.configure(self.folder / 'sign-ins.json')
        self.addCleanup(app_sign_ins.configure, None)
        app_sign_ins.store_shared('arcade-accounts', {'username': 'house', 'password': 'arcade-secret'})
        app_sign_ins.store_shared('calibre-accounts', {'username': 'admin', 'password': 'admin-secret'})
        app_sign_ins.store_shared('photos-accounts', {'token': 'photo-token'})
        self.sent = []
        self.security = FakeSecurity()
        app = Flask(__name__)
        invite_routes.register_invite_routes(app, self.security, portal=self.portal, is_admin=lambda *a: True)
        self.client = app.test_client()

    def portal(self, body=None):
        self.sent.append(body)
        if body is None:
            return {'modes': {'games': ['shared'], 'books': ['shared', 'isolated']}}
        return {'code': 'AB12', 'join_url': 'https://join', 'qr': 'cXI=', 'minutes': 30}

    def invite(self, access):
        return self.client.post('/api/invite', json={'name': 'Alex', 'access': access})

    def test_adding_people_is_for_admins(self):
        self.assertEqual(request_policy('POST', '/api/invite'), 'admin')
        self.security.role = 'user'
        self.assertEqual(self.invite({}).status_code, 403)
        self.assertEqual(self.client.get('/api/invite').status_code, 403)
        self.assertEqual(self.sent, [])

    def test_shared_logins_are_sealed_and_never_sent_in_the_clear(self):
        answer = self.invite({'games': 'shared', 'photos': 'shared', 'books': 'isolated'}).get_json()
        self.assertEqual(answer['missing'], ['Photos'])
        body = self.sent[0]
        self.assertEqual(body['shared_keys'], ['games'])
        self.assertEqual(body['services']['passwords'], 'isolated')
        self.assertEqual(body['services']['wiki'], 'none')
        self.assertNotIn('arcade-secret', json.dumps(body))
        self.assertEqual(len(body['key']), 43)

    def test_a_library_administrator_is_never_copied(self):
        self.assertEqual(self.invite({'books': 'shared'}).get_json()['missing'], ['Library'])
        self.assertEqual(self.sent[0]['shared_keys'], [])
        self.assertEqual(self.sent[0]['sealed'], '')

    def test_bad_requests_reach_no_portal(self):
        self.assertEqual(self.invite({'games': 'everything'}).status_code, 400)
        self.assertEqual(self.invite({'nope': 'shared'}).status_code, 400)
        self.assertEqual(self.client.post('/api/invite', json={'name': '', 'access': {}}).status_code, 400)
        self.assertEqual(self.sent, [])

    def test_the_bridge_key_is_made_once_and_private(self):
        first = invite_routes.bridge_key(self.folder)
        self.assertEqual(invite_routes.bridge_key(self.folder), first)
        self.assertGreaterEqual(len(first), 32)
        self.assertEqual((self.folder / 'bridge.key').stat().st_mode & 0o777, 0o600)

    @unittest.skipUnless(shutil.which('node'), 'node is not installed')
    def test_the_join_page_can_open_what_kotibot_seals(self):
        secret = os.urandom(32)
        entries = {'games': {'name': 'Arcade', 'username': 'house', 'password': 'p'}}
        script = ('require(process.argv[1]); globalThis.PiVaultVaultCrypto.open(process.argv[2], process.argv[3])'
                  '.then(v => console.log(JSON.stringify(v)))')
        opened = subprocess.run(
            ['node', '-e', script, str(VAULT_JS), invite_routes.seal(entries, secret),
             base64.urlsafe_b64encode(secret).decode().rstrip('=')], capture_output=True, text=True, timeout=30)
        self.assertEqual(json.loads(opened.stdout or 'null'), entries, opened.stderr)


if __name__ == '__main__':
    unittest.main()
