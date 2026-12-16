import importlib.util
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from server_core import app_sign_ins

ROOT = Path(__file__).resolve().parents[2] / 'deploy'
spec = importlib.util.spec_from_file_location('set_family_accounts', ROOT / 'stack/kotibot/set_family_accounts.py')
family = importlib.util.module_from_spec(spec)
spec.loader.exec_module(family)

NATIVE = {'navidrome': {'admin_username': 'robot', 'admin_password': 'x', 'library_ids': [2]},
          'lychee': {'admin_token': 'tok'}}


def server(routes):
    """A stand-in for call(): routes maps (method, path) to (status, body) or a function of the body."""
    seen = []

    def send(method, url, body=None, headers=None, form=False):
        path = url.split('/music', 1)[-1] if '/music' in url else '/' + url.split('/', 3)[-1]
        seen.append((method, path, body))
        answer = routes.get((method, path), (404, None))
        return answer(body) if callable(answer) else answer
    send.seen = seen
    return send


def jukebox_routes(existing=(), own=(200, {'id': 'n', 'isAdmin': False})):
    def login(body):
        return (200, {'token': 't', 'isAdmin': True}) if body['username'] == 'robot' else own
    return {('POST', '/auth/login'): login,
            ('GET', '/api/user'): (200, [{'userName': name} for name in existing]),
            ('GET', '/api/library'): (200, [{'id': 1}, {'id': 2}]),
            ('POST', '/api/user'): (200, {'id': 'n'}),
            ('PUT', '/api/user/n/library'): (200, {})}


class FamilyAccountsTests(unittest.TestCase):
    def test_jukebox_creates_a_plain_account_with_the_shared_library(self):
        send = server(jukebox_routes())
        entry = family.jukebox('pw', NATIVE, send=send)
        self.assertEqual(entry, {'username': 'family', 'password': 'pw'})
        made = next(body for method, path, body in send.seen if (method, path) == ('POST', '/api/user'))
        self.assertEqual((made['userName'], made['name'], made['email'], made['isAdmin']),
                         ('family', 'Jung Family', 'matthewjung@protonmail.com', False))
        libraries = next(body for method, path, body in send.seen if method == 'PUT')
        self.assertEqual(libraries, {'libraryIds': [2]})

    def test_jukebox_never_recreates_or_resets_an_existing_account(self):
        send = server(jukebox_routes(existing=['Family']))
        self.assertEqual(family.jukebox('pw', NATIVE, send=send), {'username': 'family', 'password': 'pw'})
        self.assertFalse([1 for method, path, _ in send.seen if method in ('POST', 'PUT') and path.startswith('/api/user')])

    def test_jukebox_refuses_an_administrator_login_and_a_wrong_password(self):
        self.assertIsNone(family.jukebox('pw', NATIVE, send=server(jukebox_routes(own=(200, {'isAdmin': True})))))
        self.assertIsNone(family.jukebox('pw', NATIVE, send=server(jukebox_routes(own=(401, None)))))

    def test_jukebox_stops_when_the_administrator_login_fails(self):
        routes = jukebox_routes()
        routes[('POST', '/auth/login')] = (401, None)
        with self.assertRaises(RuntimeError):
            family.jukebox('pw', NATIVE, send=server(routes))

    def photos_routes(self, existing=()):
        return {('GET', '/api/v2/UserManagement'): (200, {'data': [{'username': n} for n in existing]}),
                ('POST', '/api/v2/UserManagement'): (200, {'id': 5}),
                ('GET', '/api/v2/Auth::user'): (200, {'username': 'family'})}

    def test_photos_creates_the_account_and_returns_its_token(self):
        send = server(self.photos_routes())
        entry = family.photos('pw', NATIVE, send=send, token_for=lambda base, user, password: 'api-token')
        self.assertEqual(entry, {'token': 'api-token'})
        made = next(body for method, _, body in send.seen if method == 'POST')
        self.assertEqual(made, {'username': 'family', 'password': 'pw', 'may_upload': True, 'may_edit_own_settings': True})

    def test_photos_leaves_an_existing_account_alone(self):
        send = server(self.photos_routes(existing=['family']))
        family.photos('pw', NATIVE, send=send, token_for=lambda *args: 'api-token')
        self.assertFalse([1 for method, _, _ in send.seen if method == 'POST'])

    def test_photos_returns_none_when_the_password_gets_no_token(self):
        def refuse(*args):
            raise ValueError('no token')
        self.assertIsNone(family.photos('pw', NATIVE, send=server(self.photos_routes(existing=['family'])), token_for=refuse))

    def test_library_and_arcade_check_the_sign_in(self):
        self.assertEqual(family.check_library('pw', send=server({('GET', '/opds/shelfindex'): (200, None)})),
                         {'username': 'family', 'password': 'pw'})
        self.assertIsNone(family.check_library('pw', send=server({('GET', '/opds/shelfindex'): (401, None)})))
        self.assertEqual(family.check_arcade('pw', send=server({('POST', '/api/v1/auth/login'): (200, None)})),
                         {'username': 'family', 'password': 'pw'})
        self.assertIsNone(family.check_arcade('pw', send=server({('POST', '/api/v1/auth/login'): (400, None)})))

    def test_photos_names_the_apps_own_reason_when_the_token_is_refused(self):
        routes = {('GET', '/api/v2/UserManagement'): (406, {'message': 'Not  acceptable'})}
        with self.assertRaises(RuntimeError) as stopped:
            family.photos('pw', {'lychee': {'admin_token': 'secret-value'}}, send=server(routes), token_for=lambda *args: 't')
        self.assertIn('HTTP 406: Not acceptable', str(stopped.exception))
        self.assertNotIn('secret-value', str(stopped.exception))

    def test_reads_send_both_json_headers(self):
        seen = {}

        class Reply:
            status = 200

            def read(self, size):
                return b'[]'

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        class Opener:
            def open(self, request, timeout):
                seen.update({k.lower(): v for k, v in request.header_items()})
                return Reply()
        with mock.patch.object(family.urlrequest, 'build_opener', return_value=Opener()):
            family.call('GET', 'http://x/y')
        self.assertEqual((seen['content-type'], seen['accept']), ('application/json', 'application/json'))

    def test_merge_keeps_other_shared_logins_and_everyone_elses_entries(self):
        old = json.dumps({'shared': {'arcade-accounts': {'username': 'a', 'password': 'b'}},
                          'calibre-accounts': {'me@example.test': {'username': 'x', 'password': 'y'}}})
        new = json.loads(family.merge_shared(old, {'jukebox-accounts': {'username': 'family', 'password': 'pw'}}))
        self.assertEqual(sorted(new['shared']), ['arcade-accounts', 'jukebox-accounts'])
        self.assertIn('me@example.test', new['calibre-accounts'])
        self.assertEqual(json.loads(family.merge_shared('', {'a': 1})), {'shared': {'a': 1}})
        with self.assertRaises(ValueError):
            family.merge_shared('[]', {})

    def test_kotibot_reads_what_the_script_writes(self):
        entries = {'jukebox-accounts': {'username': 'family', 'password': 'pw one'}, 'photos-accounts': {'token': 't'}}
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, 'accounts.json')
            family.write(path, family.merge_shared('', entries), owner=None)
            self.assertEqual(oct(os.stat(path).st_mode & 0o777), '0o600')
            app_sign_ins.configure(path)
            try:
                self.assertEqual(app_sign_ins.shared('jukebox-accounts'), entries['jukebox-accounts'])
                self.assertEqual(app_sign_ins.shared('photos-accounts'), {'token': 't'})
            finally:
                app_sign_ins.configure(None)


if __name__ == '__main__':
    unittest.main()
