import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from server_core import app_sign_ins
from subsystems.media import library_accounts
from subsystems.security.portal_accounts import normalize_access


class FakeSecurity:
    def __init__(self, users):
        self.users, self.audits = users, []

    def dashboard_users(self):
        return self.users

    def audit(self, event, **details):
        self.audits.append(event)


def person(role='user', books='isolated'):
    return {'role': role, 'service_access': {'books': books}}


class LibraryAccountTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        app_sign_ins.configure(Path(folder.name, 'sign-ins.json'))
        self.addCleanup(app_sign_ins.configure, None)
        patcher = mock.patch.dict(os.environ, {'KOTIBOT_CALIBRE_URL': 'http://library.test'})
        patcher.start()
        self.addCleanup(patcher.stop)
        app_sign_ins.store('calibre-accounts', 'owner@example.com', {'username': 'admin', 'password': 'admin-secret'})
        self.users = {'owner@example.com': person('admin', 'shared'), 'new@example.com': person()}
        self.security = FakeSecurity(self.users)
        self.calls = []

    def make(self, base, name, password, email):
        self.calls.append((base, name, password, email))
        return 'made-secret'

    def test_own_access_is_a_choice(self):
        self.assertEqual(normalize_access({'books': 'isolated'})['books'], 'isolated')

    def test_an_account_is_made_once_and_its_sign_in_saved(self):
        self.assertEqual(library_accounts.ensure(self.security, make=self.make), ['new@example.com'])
        self.assertEqual(self.calls, [('http://library.test', 'admin', 'admin-secret', 'new@example.com')])
        self.assertTrue(app_sign_ins.connected('calibre-accounts', 'new@example.com'))
        self.assertEqual(library_accounts.ensure(self.security, make=self.make), [])
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(self.security.audits, ['library_account_made'])

    def test_shared_and_no_access_get_no_account(self):
        self.users['new@example.com'] = person(books='shared')
        self.users['guest@example.com'] = person(books='none')
        self.assertEqual(library_accounts.ensure(self.security, make=self.make), [])
        self.assertEqual(self.calls, [])

    def test_a_refusal_saves_nothing(self):
        def refuse(*args):
            raise library_accounts.Refused('not an administrator')
        with self.assertLogs(library_accounts.LOGGER, 'WARNING'):
            self.assertEqual(library_accounts.ensure(self.security, make=refuse), [])
        self.assertFalse(app_sign_ins.connected('calibre-accounts', 'new@example.com'))

    def test_the_password_meets_calibre_web_rules(self):
        secret = library_accounts.new_password()
        for check in (str.islower, str.isupper, str.isdigit):
            self.assertTrue(any(check(c) for c in secret))
        self.assertTrue(any(not c.isalnum() for c in secret))


if __name__ == '__main__':
    unittest.main()
