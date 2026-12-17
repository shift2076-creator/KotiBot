import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from flask import Flask

from server_core import app_sign_ins
from subsystems.people import invitations
from subsystems.people.integrations.native_http import CreatedAccount
from subsystems.people.integrations.native_http import NativeError
from subsystems.people.services import ADAPTERS, SIGN_IN
from subsystems.security import join_routes
from subsystems.security.security_routes import request_policy

PASSWORD = 'A-long-password-1'


class FakeSecurity:
    def __init__(self):
        self.users, self.audits, self.cookies, self.home = {}, [], [], {}

    def client_ip(self):
        return '10.0.0.5'

    def audit(self, event, **details):
        self.audits.append(event)

    def dashboard_session_email(self):
        return getattr(self, 'session', '')

    def dashboard_session_role(self):
        return (self.users.get(self.dashboard_session_email()) or {}).get('role', '')

    def dashboard_users(self):
        return self.users

    def check_new_password(self, email, password):
        if len(password) < 10:
            raise ValueError('password must be at least 10 characters')
        if email in self.users:
            raise ValueError('an account already uses that email')

    def add_joined_user(self, email, display_name, role, service_access, vault_user_id, password, vault_items=None):
        self.users[email] = {'role': role, 'display_name': display_name, 'service_access': service_access,
                             'vault_user_id': vault_user_id, 'vault_items': vault_items or {}}

    def claim_invite(self, email):
        return self.home.pop(email, None)

    def set_dashboard_user_services(self, email, home):
        self.users[email]['home'] = home

    def set_dashboard_cookie(self, response, email):
        self.cookies.append(email)
        response.set_cookie('kotibot_session', 'x')


class JoinRouteTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        environment = mock.patch.dict(os.environ, {'KOTIBOT_PEOPLE_FOLDER': str(self.folder / 'people'),
                                                   'KOTIBOT_JOIN_ORIGIN': 'https://join.test',
                                                   'KOTIBOT_PIVAULT_ADMIN_DIR': str(self.folder / 'admin'),
                                                   'KOTIBOT_PIVAULT_CLIENTS': str(self.folder / 'clients')})
        environment.start()
        self.addCleanup(environment.stop)
        app_sign_ins.configure(self.folder / 'sign-ins.json')
        self.addCleanup(app_sign_ins.configure, None)
        self.rollback = mock.Mock()
        adapter = SimpleNamespace(modes=('isolated',), provision=mock.Mock(
            return_value=CreatedAccount('documents', 'n1', self.rollback, sign_in=('paperless-tokens', {'token': 't'}))))
        patcher = mock.patch.dict(ADAPTERS, {'documents': adapter})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.security, self.notices = FakeSecurity(), []
        app = Flask(__name__, template_folder=str(Path(join_routes.ROOT, 'templates')))
        join_routes.register_join_routes(app, self.security, notify=lambda *a, **k: self.notices.append(a))
        self.client = app.test_client()

    def invite(self, **extra):
        return invitations.issue('Alex Morgan', 'user', {'documents': 'isolated'})[1]

    def post(self, code, **extra):
        form = {'code': code, 'username': 'alex', 'password': PASSWORD, 'password_confirm': PASSWORD,
                'vault_bundle': ''}
        form.update(extra)
        return self.client.post('/join', data=form)

    def test_the_join_page_and_its_scripts_are_public(self):
        page = self.client.get('/join')
        self.assertEqual(page.status_code, 200)
        # Nobody types an email: the form asks for a username and carries the ending the browser adds to it.
        self.assertIn(b'name="username"', page.data)
        self.assertIn(b'data-address-domain="kotibot.invalid"', page.data)
        self.assertNotIn(b'name="email"', page.data)
        for path in ('/users/kotibot.css', '/users/account-form.js', '/users/vault.js', '/users/app-icons/kotibot.png'):
            self.assertEqual(request_policy('GET', path), 'public', path)
            self.assertEqual(self.client.get(path).status_code, 200, path)
        self.assertEqual(self.client.get('/users/other.js').status_code, 404)
        self.assertEqual(request_policy('POST', '/join/plan'), 'public')
        self.assertEqual(request_policy('GET', '/users/vault-proxy/sync'), 'admin')
        self.assertEqual(request_policy('GET', '/users/complete'), 'dashboard')

    def test_joining_makes_the_account_signs_them_in_and_uses_up_the_code(self):
        code = self.invite()
        self.security.home[code] = {'contacts': 'isolated'}
        response = self.post(code)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers['Location'], '/')
        self.assertEqual(self.security.cookies, ['alex@kotibot.invalid'])
        user = self.security.users['alex@kotibot.invalid']
        self.assertEqual(user['service_access']['documents'], 'isolated')
        self.assertEqual(user['home'], {'contacts': 'isolated'})
        self.assertEqual(app_sign_ins.connected('paperless-tokens', 'alex@kotibot.invalid'), {'token': 't'})
        self.assertEqual(self.post(code).status_code, 400)

    def test_a_bad_or_taken_username_or_weak_password_is_refused_before_anything_is_made(self):
        code = self.invite()
        wrong = self.post(code, username='other@example.com')
        self.assertEqual(wrong.status_code, 400)
        self.assertIn(b'3 to 32', wrong.data)
        self.security.users['alex@kotibot.invalid'] = {'role': 'user'}
        taken = self.post(code)
        self.assertEqual(taken.status_code, 400)
        self.assertIn(b'That username is taken', taken.data)
        self.security.users.pop('alex@kotibot.invalid')
        weak = self.post(code, password='short', password_confirm='short')
        self.assertEqual(weak.status_code, 400)
        self.assertEqual(self.security.users, {})
        self.assertEqual(self.post(code).status_code, 302)

    def test_a_refused_save_takes_the_accounts_back_and_gives_the_code_back(self):
        code = self.invite()
        with mock.patch.object(FakeSecurity, 'add_joined_user', side_effect=OSError('disk')):
            response = self.post(code)
        self.assertEqual(response.status_code, 500)
        self.rollback.assert_called_once()
        self.assertEqual(self.post(code).status_code, 302)

    def passkey(self, **links):
        accounts = SimpleNamespace(recovery_link=mock.Mock(**links))
        patcher = mock.patch.dict(SIGN_IN, {'pocket_id': accounts})
        patcher.start()
        self.addCleanup(patcher.stop)
        return accounts

    def test_only_an_admin_gets_a_passkey_link_for_a_person_who_has_an_account(self):
        accounts = self.passkey(return_value='https://id.test/lc/x')
        self.security.users['sam@kotibot.invalid'] = {'role': 'user'}
        self.security.users['boss@example.com'] = {'role': 'admin'}
        ask = lambda email: self.client.post('/api/security/dashboard-users/passkey-link', json={'email': email})
        self.security.session = 'sam@kotibot.invalid'
        self.assertEqual(ask('sam').status_code, 403)
        accounts.recovery_link.assert_not_called()
        self.security.session = 'boss@example.com'
        done = ask('Sam')
        self.assertEqual(done.get_json(), {'ok': True, 'link': 'https://id.test/lc/x', 'minutes': 60})
        self.assertEqual(done.headers['Cache-Control'], 'no-store')
        accounts.recovery_link.assert_called_once_with('sam@kotibot.invalid')
        self.assertIn('passkey_link_made', self.security.audits)
        self.assertEqual(ask('nobody').status_code, 404)
        self.assertEqual(accounts.recovery_link.call_count, 1)

    def test_a_missing_pocket_id_account_or_a_silent_pocket_id_is_reported_not_guessed(self):
        self.security.users['sam@kotibot.invalid'] = {'role': 'user'}
        self.security.users['boss@example.com'] = {'role': 'admin'}
        self.security.session = 'boss@example.com'
        ask = lambda: self.client.post('/api/security/dashboard-users/passkey-link', json={'email': 'sam'})
        with mock.patch.dict(SIGN_IN, clear=True):
            self.assertEqual(ask().status_code, 503)
        self.passkey(return_value=None)
        self.assertEqual(ask().status_code, 404)
        self.passkey(side_effect=NativeError('Sign-in'))
        self.assertEqual(ask().status_code, 502)

    def test_the_passkey_link_route_is_an_admin_route(self):
        self.assertEqual(request_policy('POST', '/api/security/dashboard-users/passkey-link'), 'admin')

    def test_the_plan_needs_a_valid_code(self):
        code = self.invite()
        good = self.client.post('/join/plan', data={'code': code, 'username': 'alex'})
        self.assertEqual(good.get_json(), {'vault_required': False})
        bad = self.client.post('/join/plan', data={'code': 'ZZZZZZ', 'username': 'alex'})
        self.assertEqual(bad.status_code, 400)

    def test_the_apps_page_needs_their_own_session_and_the_proxy_needs_an_admin(self):
        self.assertEqual(self.client.get('/users/complete').status_code, 302)
        self.security.users['pat@example.com'] = {'role': 'user', 'vault_user_id': '', 'service_access': {}}
        self.security.session = 'pat@example.com'
        self.assertEqual(self.client.get('/users/complete').status_code, 403)
        self.assertEqual(self.client.get('/users/vault-proxy/sync').status_code, 403)
        self.assertEqual(self.client.get('/users/clients/android').status_code, 403)

    def test_a_person_with_a_vault_downloads_only_the_approved_copy(self):
        import hashlib
        from subsystems.pivault_admin import client_packages
        data = b'apk bytes'
        meta = {'version': '2026.10.0', 'sha256': hashlib.sha256(data).hexdigest(), 'size': len(data),
                'url': 'https://github.com/bitwarden/android/releases/download/v1/app.apk',
                'release_url': 'https://github.com/bitwarden/android/releases/tag/v1'}
        with mock.patch.object(client_packages, 'validate_release', side_effect=lambda client, data: data):
            client_packages.record_release('android', meta)
        self.security.users['pat@example.com'] = {'role': 'user', 'vault_user_id': 'v1',
                                                  'service_access': {'passwords': 'isolated'}}
        self.security.session = 'pat@example.com'
        self.assertEqual(self.client.get('/users/clients/android').status_code, 404)
        with mock.patch.object(client_packages, '_publish', wraps=client_packages._publish):
            release = client_packages._releases(None, 'latest_id')
        release = next(iter(release.values()))
        with client_packages.store.connect() as db:
            db.execute('UPDATE client_packages SET current_id = latest_id WHERE client = ?', ('android',))
        path = client_packages.release_path(release)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        answer = self.client.get('/users/clients/android')
        self.assertEqual(answer.status_code, 200)
        self.assertEqual(answer.data, data)
        self.assertIn('Bitwarden-2026.10.0.apk', answer.headers['Content-Disposition'])
        self.assertEqual(self.client.get('/users/clients/nothing').status_code, 404)

    def test_off_without_the_people_folder(self):
        with mock.patch.dict(os.environ, {'KOTIBOT_PEOPLE_FOLDER': ''}):
            app = Flask(__name__)
            self.assertFalse(join_routes.register_join_routes(app, self.security))
            self.assertEqual(app.test_client().get('/join').status_code, 404)


if __name__ == '__main__':
    unittest.main()


class LocalInvitationTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        environment = mock.patch.dict(os.environ, {'KOTIBOT_PEOPLE_FOLDER': str(Path(folder.name) / 'people'),
                                                   'KOTIBOT_JOIN_ORIGIN': 'https://join.test'})
        environment.start()
        self.addCleanup(environment.stop)
        patcher = mock.patch.dict(ADAPTERS, {'documents': SimpleNamespace(modes=('isolated',), provision=mock.Mock())})
        patcher.start()
        self.addCleanup(patcher.stop)
        join_routes.configure_people()

    def test_add_user_makes_a_local_invitation_that_a_status_check_can_follow(self):
        from subsystems.security import invite_routes
        offered = invite_routes.call_portal()['modes']
        self.assertEqual(offered['documents'], ['isolated'])
        made = invite_routes.call_portal({'name': 'Alex', 'role': 'user',
                                          'services': {'documents': 'isolated'}, 'shared_keys': [], 'sealed': '',
                                          'key': ''})
        self.assertEqual(made['join_url'], 'https://join.test/join')
        self.assertEqual(invite_routes.call_portal({'status': made['code']})['state'], 'open')
        invite_routes.call_portal({'cancel': made['code']})
        self.assertEqual(invite_routes.call_portal({'status': made['code']})['state'], 'ended')
        with self.assertRaises(invite_routes.PortalError):
            invite_routes.call_portal({'name': 5, 'services': {}})
