from io import StringIO
from unittest import mock

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

from portal.models import User
from portal.services import ADAPTERS


class FakeAdmin:
    def __init__(self, rows):
        self.rows = rows
        self.calls = []

    def request(self, method, path, body=None):
        self.calls.append((method, path))
        return self.rows if method == 'GET' else {}


class FakeAdapter:
    admin_token = 'x'

    def __init__(self, admin):
        self.client = mock.Mock(admin=lambda token: admin)


class DeleteVaultUserTests(TestCase):
    def run_command(self, rows, *args):
        admin = FakeAdmin(rows)
        out = StringIO()
        with mock.patch.dict(ADAPTERS, {'passwords': FakeAdapter(admin)}):
            call_command('delete_vault_user', *args, stdout=out)
        return admin, out.getvalue()

    def test_without_confirm_only_reports(self):
        admin, text = self.run_command([{'id': 'abc', 'email': 'old@example.com'}], 'old@example.com')
        self.assertIn('Would delete', text)
        self.assertEqual(admin.calls, [('GET', '/admin/users')])

    def test_confirm_deletes_that_account(self):
        admin, text = self.run_command([{'id': 'abc', 'email': 'old@example.com'}, {'id': 'z', 'email': 'keep@example.com'}],
                                       'old@example.com', '--confirm', 'old@example.com')
        self.assertIn(('POST', '/admin/users/abc/delete'), admin.calls)
        self.assertEqual(len(admin.calls), 2)

    def test_refuses_a_portal_user(self):
        User.objects.create(email='real@example.com')
        with self.assertRaises(CommandError):
            self.run_command([{'id': 'abc', 'email': 'real@example.com'}], 'real@example.com', '--confirm', 'real@example.com')

    def test_unknown_email_deletes_nothing(self):
        with self.assertRaises(CommandError):
            self.run_command([{'id': 'abc', 'email': 'other@example.com'}], 'old@example.com', '--confirm', 'old@example.com')
