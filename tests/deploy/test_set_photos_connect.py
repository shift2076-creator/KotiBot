import importlib.util
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    'set_photos_connect', Path(__file__).resolve().parents[2] / 'deploy/stack/kotibot/set_photos_connect.py')
connect = importlib.util.module_from_spec(spec)
spec.loader.exec_module(connect)

NATIVE = {'lychee': {'admin_token': 'old'}}


def fake(users, *, make=200, new_sees=True):
    calls = []

    def send(method, url, body=None, headers=None, **_):
        calls.append((method, headers.get('Authorization'), body))
        if method == 'POST':
            return make, {'id': 5}
        token = headers.get('Authorization')
        if token == 'Bearer old':
            return 200, users
        return (200, [{'username': 'kotibot-connect'}]) if new_sees else (403, {'message': 'Forbidden'})
    return send, calls


class ConnectTests(unittest.TestCase):
    def test_makes_an_administrator_when_missing_and_returns_a_proven_token(self):
        send, calls = fake([{'username': 'admin'}])
        token = connect.connect('pw', NATIVE, send=send, token_for=lambda base, user, password: 'NEW', promote=lambda: True)
        self.assertEqual(token, 'NEW')
        post = [c for c in calls if c[0] == 'POST'][0]
        self.assertEqual(post[2]['username'], 'kotibot-connect')
        self.assertNotIn('may_administrate', post[2])

    def test_an_existing_account_is_reused_not_recreated(self):
        send, calls = fake({'data': [{'username': 'Kotibot-Connect'}]})
        connect.connect('pw', NATIVE, send=send, token_for=lambda *a: 'NEW', promote=lambda: True)
        self.assertFalse([c for c in calls if c[0] == 'POST'])

    def test_a_token_that_cannot_manage_accounts_is_refused(self):
        send, _ = fake([], new_sees=False)
        with self.assertRaises(RuntimeError) as stopped:
            connect.connect('pw', NATIVE, send=send, token_for=lambda *a: 'NEW', promote=lambda: True)
        self.assertNotIn('NEW', str(stopped.exception))

    def test_a_stale_current_token_stops_before_anything_is_made(self):
        def send(method, url, body=None, headers=None, **_):
            return 400, {'message': 'Invalid token'}
        with self.assertRaises(RuntimeError):
            connect.connect('pw', NATIVE, send=send, token_for=lambda *a: 'NEW', promote=lambda: True)

    def test_a_database_that_refuses_the_admin_flag_stops_the_run(self):
        send, _ = fake([{'username': 'kotibot-connect'}])
        with self.assertRaises(RuntimeError):
            connect.connect('pw', NATIVE, send=send, token_for=lambda *a: 'NEW', promote=lambda: False)

    def test_a_wrong_password_names_no_secret(self):
        send, _ = fake([{'username': 'kotibot-connect'}])

        def refuse(*a):
            raise OSError('nope')
        with self.assertRaises(RuntimeError) as stopped:
            connect.connect('hunter2', NATIVE, send=send, token_for=refuse, promote=lambda: True)
        self.assertNotIn('hunter2', str(stopped.exception))


if __name__ == '__main__':
    unittest.main()
