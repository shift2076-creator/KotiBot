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

    def __init__(self):
        self.remembered = []

    def audit(self, event, **details):
        pass

    def remember_invite(self, email, home):
        self.remembered.append((email, home))

    def remember_invite_phone(self, code, email):
        self.phones = getattr(self, 'phones', {}) | {code: email}

    def forget_invite_phone(self, code):
        self.phones = {key: value for key, value in getattr(self, 'phones', {}).items() if key != code}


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
            return {'modes': {'games': ['shared'], 'books': ['shared', 'isolated'], 'passwords': ['isolated']}}
        if 'cancel' in body:
            return {'ok': True}
        if 'status' in body:
            return {'state': 'joined', 'services': {'books': 'created', 'passwords': 'failed', 'weird': 'x'}}
        return {'code': 'AB12CD', 'join_url': 'https://join', 'qr': 'cXI=', 'minutes': 30}

    def invite(self, access, **extra):
        return self.client.post('/api/invite', json={'name': 'Alex', 'email': 'Alex@Example.com',
                                                    'access': access, **extra})

    def test_rows_are_grouped_media_office_then_smart_home_and_alphabetical(self):
        keys = [row[0] for row in invite_routes.ROWS]
        self.assertEqual(keys, ['games', 'music', 'books', 'videos', 'contacts', 'documents', 'passwords', 'photos', 'wiki',
                                'kotibot_controls', 'kotibot_monitor'])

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
        self.assertEqual(self.client.post('/api/invite', json={'name': '', 'email': 'a@b.co', 'access': {}}).status_code, 400)
        for email in ('', 'nobody', 'a@b', 'a b@c.co'):
            self.assertEqual(self.client.post('/api/invite', json={'name': 'Alex', 'email': email, 'access': {}}).status_code, 400, email)
        self.assertEqual(self.invite({}, role='owner').status_code, 400)
        self.assertEqual(self.invite({'contacts': 'shared'}).status_code, 400)
        self.assertEqual(self.sent, [])

    def test_the_code_is_kept_so_the_phone_it_belongs_to_can_be_approved_and_cancelling_forgets_it(self):
        self.assertEqual(self.invite({}).status_code, 200)
        self.assertEqual(self.security.phones, {'AB12CD': 'alex@example.com'})
        self.client.post('/api/invite/cancel', json={'code': 'AB12CD'})
        self.assertEqual(self.security.phones, {})

    def test_the_list_has_every_row_in_order_with_what_each_can_give(self):
        rows = self.client.get('/api/invite').get_json()['services']
        self.assertEqual([row['key'] for row in rows], ['games', 'books', 'contacts', 'passwords', 'kotibot_controls', 'kotibot_monitor'])
        self.assertEqual([row['name'] for row in rows], ['Arcade', 'Library', 'Contacts', 'Password Manager', 'Controls', 'Monitor'])
        by_key = {row['key']: row['modes'] for row in rows}
        self.assertEqual(by_key['games'], ['shared', 'none'])
        self.assertEqual(by_key['books'], ['shared', 'isolated', 'none'])
        self.assertEqual(by_key['contacts'], ['isolated', 'none'])
        self.assertEqual(by_key['passwords'], ['isolated', 'none'])
        self.assertEqual(by_key['kotibot_controls'], ['shared', 'none'])
        self.assertEqual(by_key['kotibot_monitor'], ['shared', 'none'])
        self.assertEqual({row['key']: row['detail'] for row in rows}['books'], 'Calibre-Web')

    def test_a_smart_home_page_is_left_off_when_the_admin_chooses_no_access(self):
        self.assertEqual(self.invite({'kotibot_controls': 'none', 'kotibot_monitor': 'shared'}).status_code, 200)
        self.assertNotIn('kotibot', json.dumps(self.sent[0]))
        self.assertEqual(self.security.remembered[-1][1]['kotibot_controls'], 'off')
        self.assertEqual(self.security.remembered[-1][1]['kotibot_monitor'], 'on')
        self.assertEqual(self.invite({'kotibot_monitor': 'isolated'}).status_code, 400)

    def test_a_smart_home_page_defaults_on_and_contacts_stays_in_kotibot(self):
        self.assertEqual(self.invite({'games': 'none', 'contacts': 'none'}).status_code, 200)
        body = self.sent[0]
        self.assertNotIn('kotibot_controls', json.dumps(body))
        self.assertNotIn('contacts', json.dumps(body))
        self.assertEqual((body['email'], body['role']), ('alex@example.com', 'user'))
        self.assertEqual(self.security.remembered, [('alex@example.com', {
            'kotibot_controls': 'on', 'kotibot_monitor': 'on', 'contacts': 'none'})])

    def test_no_password_manager_is_passed_on_and_no_shared_logins_are_sealed(self):
        self.assertEqual(self.invite({'games': 'shared', 'passwords': 'none'}).status_code, 200)
        body = self.sent[0]
        self.assertEqual(body['services']['passwords'], 'none')
        self.assertEqual(body['shared_keys'], [])
        self.assertEqual(self.invite({'games': 'shared'}).status_code, 200)
        self.assertEqual(self.sent[1]['services']['passwords'], 'isolated')

    def test_nothing_is_remembered_for_a_refused_invite(self):
        self.invite({}, role='admin')
        self.assertEqual(self.sent[0]['role'], 'admin')
        self.assertEqual(self.security.remembered[-1][1]['kotibot_controls'], 'on')
        before = len(self.security.remembered)
        self.invite({'nope': 'shared'})
        self.assertEqual(len(self.security.remembered), before)

    def test_status_names_each_account_and_hides_anything_odd(self):
        found = self.client.post('/api/invite/status', json={'code': 'AB12CD'}).get_json()
        self.assertEqual(found['state'], 'joined')
        self.assertEqual(found['services'], [{'name': 'Library', 'state': 'created'},
                                             {'name': 'Password Manager', 'state': 'failed'},
                                             {'name': 'weird', 'state': 'waiting'}])
        self.assertEqual(self.sent[-1], {'status': 'AB12CD'})
        self.security.role = 'user'
        self.assertEqual(self.client.post('/api/invite/status', json={'code': 'AB12CD'}).status_code, 403)

    def test_cancelling_reaches_the_portal_and_is_for_admins(self):
        self.assertEqual(self.client.post('/api/invite/cancel', json={'code': 'AB12CD'}).get_json(), {'ok': True})
        self.assertEqual(self.sent[-1], {'cancel': 'AB12CD'})
        self.security.role = 'user'
        self.assertEqual(self.client.post('/api/invite/cancel', json={'code': 'AB12CD'}).status_code, 403)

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
