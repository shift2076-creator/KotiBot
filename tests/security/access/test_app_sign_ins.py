import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from flask import Flask

from server_core import app_sign_ins
from subsystems.security.app_sign_in_routes import register_app_sign_in_routes
from subsystems.security.security_routes import request_policy


class FakeSecurity:
    def __init__(self):
        self.email, self.user_removed, self.role = 'a@example.com', [], 'admin'
        self.users = {'a@example.com': {}, 'new@example.com': {'service_access': {'music': 'shared'}},
                      'own@example.com': {'service_access': {'music': 'isolated'}}}

    def dashboard_users(self):
        return self.users

    def dashboard_session_role(self):
        return self.role

    def dashboard_session_email(self):
        return self.email

    def _rate_limit(self, *args):
        return 0

    def audit(self, *args, **kwargs):
        pass


class AppSignInTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(app_sign_ins.configure, None)
        self.file = Path(folder.name, 'sign-ins', 'accounts.json')
        creds = Path(folder.name, 'credentials')
        creds.mkdir(mode=0o700)
        self.creds = creds
        patch = mock.patch.dict(os.environ, {
            'KOTIBOT_CREDENTIALS_DIR': str(creds), 'KOTIBOT_JUKEBOX_URL': 'http://jukebox',
            'KOTIBOT_PAPERLESS_URL': 'http://paper'}, clear=False)
        patch.start()
        self.addCleanup(patch.stop)
        self.security, self.answer, self.sent = FakeSecurity(), (200, b'{}'), []
        app = Flask(__name__)
        register_app_sign_in_routes(app, self.security, path=self.file, send=self.send)
        self.client = app.test_client()

    def send(self, url, **options):
        self.sent.append(url)
        return self.answer

    def save(self, key, **body):
        return self.client.post('/api/app-sign-ins/' + key, json=body)

    def test_saves_after_the_app_accepts_and_never_returns_the_password(self):
        reply = self.save('jukebox', username='alex', secret='made-up')
        self.assertEqual(reply.status_code, 200)
        self.assertNotIn('made-up', reply.get_data(as_text=True))
        row = next(row for row in reply.json['apps'] if row['key'] == 'jukebox')
        self.assertEqual((row['connected'], row['username']), (True, 'alex'))
        self.assertEqual(self.file.stat().st_mode & 0o777, 0o600)
        stored = json.loads(app_sign_ins.read('jukebox-accounts'))
        self.assertEqual(stored['a@example.com']['password'], 'made-up')

    def test_jukebox_is_asked_under_its_path(self):
        self.save('jukebox', username='alex', secret='made-up')
        self.assertEqual(self.sent, ['http://jukebox/music/auth/login'])

    def test_a_refused_sign_in_is_not_saved(self):
        self.answer = (401, b'')
        self.assertEqual(self.save('jukebox', username='alex', secret='bad').json['error'], 'sign_in_refused')
        self.assertFalse(self.file.exists())

    def test_documents_keeps_the_token_and_not_the_password(self):
        self.answer = (200, b'{"token": "0123456789abcdef0123"}')
        self.save('documents', username='alex', secret='made-up')
        self.assertNotIn('made-up', self.file.read_text())
        self.assertIn('0123456789abcdef0123', app_sign_ins.read('paperless-tokens'))

    def test_documents_accepts_a_token_without_a_password(self):
        self.assertEqual(self.save('documents', secret='0123456789abcdef0123').status_code, 200)
        self.assertTrue(self.sent[-1].startswith('http://paper/api/documents/'))

    def test_older_entries_stay_and_the_new_one_wins(self):
        older = self.creds / 'jukebox-accounts'
        older.write_text(json.dumps({'A@example.com': {'username': 'old', 'password': 'x'},
                                     'b@example.com': {'username': 'bee', 'password': 'y'}}) + '\n')
        older.chmod(0o600)
        self.save('jukebox', username='new', secret='made-up')
        merged = json.loads(app_sign_ins.read('jukebox-accounts'))
        self.assertEqual(merged['a@example.com']['username'], 'new')
        self.assertEqual(merged['b@example.com']['username'], 'bee')

    def test_remove_and_removed_account(self):
        self.save('jukebox', username='alex', secret='made-up')
        self.save('jukebox', remove=True)
        self.assertEqual(app_sign_ins.read('jukebox-accounts'), '')
        self.save('jukebox', username='alex', secret='made-up')
        for callback in self.security.user_removed:
            callback('a@example.com')
        self.assertNotIn('made-up', self.file.read_text())

    def test_a_shared_login_serves_people_with_shared_access_only(self):
        self.assertEqual(self.save('jukebox', username='family', secret='made-up', shared=True).status_code, 200)
        people = json.loads(app_sign_ins.read('jukebox-accounts'))
        self.assertEqual(sorted(people), ['new@example.com'])
        self.assertEqual(people['new@example.com']['username'], 'family')
        self.security.email, self.security.role = 'new@example.com', 'user'
        reply = self.client.get('/api/app-sign-ins')
        row = next(row for row in reply.json['apps'] if row['key'] == 'jukebox')
        self.assertEqual((row['connected'], row['given'], reply.json['shared']), (False, True, []))
        self.assertNotIn('made-up', reply.get_data(as_text=True))

    def test_the_shared_login_can_be_left_out(self):
        app_sign_ins.store_shared('jukebox-accounts', {'username': 'ear', 'password': 'x'})
        self.assertIn('new@example.com', json.loads(app_sign_ins.read('jukebox-accounts')))
        self.assertEqual(app_sign_ins.read('jukebox-accounts', with_shared=False) or '', '')

    def test_their_own_sign_in_wins_over_the_shared_one(self):
        self.save('jukebox', username='family', secret='made-up', shared=True)
        self.security.email = 'new@example.com'
        self.save('jukebox', username='mine', secret='made-up')
        self.assertEqual(json.loads(app_sign_ins.read('jukebox-accounts'))['new@example.com']['username'], 'mine')

    def test_only_an_admin_shares_and_never_an_administrator_login(self):
        self.answer = (200, b'{"isAdmin": true}')
        reply = self.save('jukebox', username='boss', secret='made-up', shared=True)
        self.assertEqual(reply.json['error'], 'administrator_login')
        self.security.role = 'user'
        self.assertEqual(self.save('jukebox', username='a', secret='b', shared=True).status_code, 403)
        self.assertEqual(self.save('documents', secret='0123456789abcdef', shared=True).status_code, 403)
        self.assertFalse(self.file.exists())

    def test_needs_a_person_and_a_signed_in_session(self):
        self.security.email = ''
        self.assertEqual(self.save('jukebox', username='a', secret='b').status_code, 403)
        self.assertEqual(self.sent, [])
        self.assertEqual(request_policy('POST', '/api/app-sign-ins/jukebox'), 'dashboard')


if __name__ == '__main__':
    unittest.main()
