import base64
import json
import unittest
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

from flask import Flask

from subsystems.security.pocket_id_login import STATE_COOKIE, register_pocket_id_login
from subsystems.security.security_routes import request_policy

ISSUER = 'https://id.example.test'
CLIENT = json.dumps({'issuer': ISSUER, 'client_id': 'kotibot-home', 'client_secret': 'made-up'})


class FakeSecurity:
    config = SimpleNamespace(allowed_origins=(('https', 'kotibot.example.test', 443),))

    def __init__(self):
        self.signed_in, self.events = [], []

    def _rate_limit(self, *args):
        return 0

    def client_ip(self):
        return '192.0.2.5'

    def audit(self, event, **details):
        self.events.append((event, details.get('reason', '')))

    def dashboard_users(self):
        return {'a@example.com': {}}

    def set_dashboard_cookie(self, response, email):
        self.signed_in.append(email)


class PocketIdLoginTests(unittest.TestCase):
    def setUp(self):
        self.security, self.changes, self.sent = FakeSecurity(), {}, []
        self.app = Flask(__name__)
        self.app.add_url_rule('/', 'dashboard', lambda: '')
        register_pocket_id_login(self.app, self.security, read=lambda name: CLIENT, fetch=self.fetch,
                                 clock=lambda: 1000)
        self.client = self.app.test_client()

    def fetch(self, url, form=None):
        if form is None:
            return {'issuer': ISSUER, 'authorization_endpoint': ISSUER + '/authorize',
                    'token_endpoint': ISSUER + '/api/oidc/token'}
        self.sent.append(form)
        claims = {'iss': ISSUER, 'aud': ['kotibot-home'], 'exp': 2000, 'nonce': self.nonce,
                  'email': 'A@example.com', 'email_verified': True}
        claims.update(self.changes)
        body = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip('=')
        return {'id_token': 'e30.' + body + '.sig'}

    def get(self, path):
        return self.client.get(path, base_url='https://kotibot.example.test')

    def begin(self):
        response = self.get('/auth/pocket-id/start')
        query = parse_qs(urlsplit(response.headers['Location']).query)
        self.nonce = query['nonce'][0]
        return response, query

    def finish(self, state):
        return self.get('/auth/pocket-id/callback?code=abc&state=' + state)

    def test_signs_in_the_account_with_that_email(self):
        response, query = self.begin()
        self.assertEqual(query['redirect_uri'], ['https://kotibot.example.test/auth/pocket-id/callback'])
        self.assertEqual(query['code_challenge_method'], ['S256'])
        cookie = response.headers['Set-Cookie']
        self.assertIn('SameSite=Lax', cookie)
        self.assertIn('HttpOnly', cookie)
        done = self.finish(query['state'][0])
        self.assertEqual(done.status_code, 200)
        self.assertEqual(self.security.signed_in, ['a@example.com'])
        self.assertIn('http-equiv="refresh"', done.get_data(as_text=True))
        self.assertIn('code_verifier', self.sent[0])

    def test_a_reply_is_used_once(self):
        _, query = self.begin()
        self.finish(query['state'][0])
        self.client.set_cookie(STATE_COOKIE, query['state'][0], domain='kotibot.example.test', path='/auth/pocket-id')
        self.assertEqual(self.finish(query['state'][0]).status_code, 303)
        self.assertEqual(len(self.security.signed_in), 1)

    def test_refuses_bad_answers(self):
        for changes in ({'email_verified': False}, {'email': 'b@example.com'}, {'nonce': 'other'},
                        {'aud': 'someone-else'}, {'exp': 999}, {'iss': 'https://evil.test'}):
            with self.subTest(changes=changes):
                self.changes = changes
                _, query = self.begin()
                self.assertIn('login_error=sso', self.finish(query['state'][0]).headers['Location'])
        self.assertEqual(self.security.signed_in, [])

    def test_refuses_a_state_from_another_browser(self):
        _, query = self.begin()
        self.client.delete_cookie(STATE_COOKIE, domain='kotibot.example.test', path='/auth/pocket-id')
        self.assertIn('login_error=sso', self.finish(query['state'][0]).headers['Location'])
        self.assertEqual(self.sent, [])

    def test_unknown_host_is_not_sent_to_the_provider(self):
        response = self.client.get('/auth/pocket-id/start', base_url='https://other.test')
        self.assertIn('login_error=sso', response.headers['Location'])

    def test_only_the_two_get_routes_are_public(self):
        for path in ('/auth/pocket-id/start', '/auth/pocket-id/callback'):
            self.assertEqual(request_policy('GET', path), 'public')
            self.assertEqual(request_policy('POST', path), 'dashboard')


if __name__ == '__main__':
    unittest.main()
