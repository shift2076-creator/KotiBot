import base64
import json
import unittest
from urllib import parse as urlparse

from flask import Flask

from subsystems.security.app_gate import PASSWORD_COOKIE, register_app_gate
from subsystems.security.pocket_id_login import PocketIdLogin
from subsystems.security.security_routes import request_policy
from tests.security.access.test_pocket_id_login import CLIENT, FakeSecurity, ISSUER

MUSIC = 'https://music.kotibot.lan'
EMAIL = 'a@example.com'
PAGE = {'X-Forwarded-Uri': '/music/', 'X-Forwarded-Method': 'GET', 'Sec-Fetch-Dest': 'document'}


class AppGateTests(unittest.TestCase):
    def setUp(self):
        self.security = FakeSecurity()
        self.record = {}
        self.shared_reads = []
        self.security.dashboard_users = lambda: {EMAIL: self.record}
        self.accounts = {EMAIL: {'username': 'alex', 'password': 'made-up'}}
        app = Flask(__name__)
        login = PocketIdLogin(self.security, read=lambda name: CLIENT, fetch=self.fetch, clock=lambda: 1000)
        register_app_gate(app, self.security, login, read=self.read)
        self.client = app.test_client()

    def read(self, name, *, with_shared=True):
        self.shared_reads.append((name, with_shared))
        return json.dumps(self.accounts)

    def fetch(self, url, form=None):
        if form is None:
            return {'issuer': ISSUER, 'authorization_endpoint': ISSUER + '/authorize',
                    'token_endpoint': ISSUER + '/api/oidc/token'}
        claims = {'iss': ISSUER, 'aud': ['kotibot-home'], 'exp': 2000, 'nonce': self.nonce,
                  'email': EMAIL, 'email_verified': True}
        body = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip('=')
        return {'id_token': 'e30.' + body + '.sig'}

    def get(self, path, base=MUSIC, **options):
        return self.client.get(path, base_url=base, **options)

    def sign_in(self):
        start = self.get('/auth/gate/music/start')
        query = dict(urlparse.parse_qsl(urlparse.urlsplit(start.location).query))
        self.assertEqual(query['redirect_uri'], MUSIC + '/auth/gate/music/callback')
        self.nonce = query['nonce']
        return self.get('/auth/gate/music/callback?code=c&state=' + query['state'])

    def test_a_shared_library_login_never_signs_a_browser_in(self):
        from subsystems.security.app_gate import APPS, AppGate
        gate = AppGate(self.security, None, read=self.read)
        gate.app_user(APPS['library'], EMAIL)
        gate.app_user(APPS['music'], EMAIL)
        self.assertEqual(self.shared_reads, [('calibre-accounts', False), ('jukebox-accounts', True)])

    def test_opening_the_page_signs_in_and_then_names_the_app_user(self):
        self.assertEqual(self.get('/auth/gate/music/check', headers=PAGE).location, '/auth/gate/music/start')
        self.assertEqual(self.sign_in().location, '/music/')
        reply = self.get('/auth/gate/music/check', headers=PAGE)
        self.assertEqual((reply.status_code, reply.headers['X-Gate-User']), (204, 'alex'))

    def test_other_requests_pass_through_unnamed(self):
        reply = self.get('/auth/gate/music/check', headers={'X-Forwarded-Uri': '/music/api/song'})
        self.assertEqual(reply.status_code, 204)
        self.assertNotIn('X-Gate-User', reply.headers)

    def test_no_connected_sign_in_means_the_password_page(self):
        self.accounts.clear()
        reply = self.sign_in()
        self.assertEqual(reply.status_code, 401)
        self.assertIn('Settings, Services', reply.get_data(as_text=True))
        self.assertIsNotNone(self.client.get_cookie(PASSWORD_COOKIE, domain='music.kotibot.lan'))
        self.assertEqual(self.get('/auth/gate/music/check', headers=PAGE).status_code, 204)

    def test_access_removed_or_password_changed_ends_the_name(self):
        self.sign_in()
        self.record['service_access'] = {'music': 'none'}
        self.assertNotIn('X-Gate-User', self.get('/auth/gate/music/check').headers)
        self.record['service_access'] = {}
        self.record['session_version'] = 2
        self.assertNotIn('X-Gate-User', self.get('/auth/gate/music/check').headers)

    def test_only_on_the_app_name_and_public(self):
        self.assertEqual(self.get('/auth/gate/music/check', base='https://kotibot.lan').status_code, 404)
        self.assertEqual(request_policy('GET', '/auth/gate/music/check'), 'public')
        self.assertEqual(request_policy('POST', '/auth/gate/music/check'), 'dashboard')


if __name__ == '__main__':
    unittest.main()
