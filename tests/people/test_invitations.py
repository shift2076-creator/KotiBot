import tempfile
import time
from unittest import TestCase
from unittest.mock import patch

from subsystems.people import invitations
from subsystems.people.errors import AccountError


class InvitationTests(TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        invitations.configure(self.folder.name)

    def issue(self, **kwargs):
        return invitations.issue(kwargs.pop('name', 'Alex Morgan'), 'user', {}, **kwargs)

    def test_a_code_opens_its_invitation_however_it_is_typed(self):
        row, code = self.issue(email='alex@example.com')
        self.assertEqual(len(code), 6)
        for typed in (code, code.lower(), code[:3] + '-' + code[3:], ' ' + code + ' '):
            self.assertEqual(invitations.find_valid(typed)['id'], row['id'])
        self.assertEqual(row['email'], 'alex@example.com')

    def test_the_code_itself_is_never_stored(self):
        _, code = self.issue()
        raw = open(self.folder.name + '/people.db', 'rb').read()
        self.assertNotIn(code.encode(), raw)

    def test_bad_names_and_roles_are_refused(self):
        for name in ('', ' ', 'x' * 81, 'a‮b'):
            with self.assertRaises(AccountError):
                invitations.issue(name, 'user', {})
        with self.assertRaises(AccountError):
            invitations.issue('Alex', 'owner', {})

    def test_one_use_only_and_a_failed_join_returns_it(self):
        row, code = self.issue()
        self.assertTrue(invitations.claim(row['id']))
        self.assertFalse(invitations.claim(row['id']))
        with self.assertRaises(AccountError):
            invitations.find_valid(code)
        invitations.record_progress(row['id'], 'photos', 'created')
        invitations.record_progress(row['id'], 'documents', 'failed')
        invitations.release(row['id'])
        self.assertEqual(invitations.find_valid(code)['progress'], {'documents': 'failed'})

    def test_it_runs_out_and_its_key_goes_with_it(self):
        row, code = self.issue()
        invitations.attach(row['id'], shared_keys=['books'], sealed='2.x|y|z', secret='k' * 43)
        with patch('time.time', return_value=time.time() + 31 * 60):
            with self.assertRaises(AccountError):
                invitations.find_valid(code)
            self.issue(name='Someone else')
            self.assertEqual(invitations.status(code)['state'], 'ended')
        with invitations._db() as db:
            kept = db.execute('SELECT shared_sealed, shared_secret FROM invitations WHERE id=?', (row['id'],)).fetchone()
        self.assertEqual(tuple(kept), ('', ''))

    def test_cancelling_ends_it_now(self):
        row, code = self.issue()
        invitations.cancel(code)
        with self.assertRaises(AccountError):
            invitations.find_valid(code)
        with self.assertRaises(AccountError):
            invitations.cancel(code)

    def test_status_lists_what_each_service_reached(self):
        row, code = invitations.issue('Alex', 'user', {'documents': 'none', 'wiki': 'shared'})
        self.assertEqual(invitations.status(code)['state'], 'open')
        invitations.claim(row['id'])
        self.assertEqual(invitations.status(code)['state'], 'joined')
        with self.assertRaises(AccountError):
            invitations.status('ZZZZZZ')

    def test_one_device_is_limited_and_another_is_not(self):
        self.assertTrue(all(invitations.rate_limit('10.0.0.1', 'join') for _ in range(12)))
        self.assertFalse(invitations.rate_limit('10.0.0.1', 'join'))
        self.assertTrue(invitations.rate_limit('10.0.0.2', 'join'))
