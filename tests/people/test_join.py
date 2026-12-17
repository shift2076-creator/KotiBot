import tempfile
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from subsystems.people import invitations, join
from subsystems.people.errors import AccountError
from subsystems.people.integrations.native_http import CreatedAccount
from subsystems.people.services import ADAPTERS


class JoinTests(TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        invitations.configure(folder.name)
        join.configure('test-secret')
        self.rollback = Mock()
        patcher = patch.dict(ADAPTERS, {'documents': self.adapter(self.rollback)})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.notes = []
        self.notify = lambda title, message, details: self.notes.append((title, details))

    def invite(self, services=None):
        return invitations.issue('Alex Morgan', 'user', services or {'documents': 'isolated'})

    def run_join(self, code, **kwargs):
        args = dict(username='alex', password='A-long-password-1', confirm='A-long-password-1',
                    posted_bundle='', ip='10.0.0.1', save=Mock(), notify=self.notify)
        args.update(kwargs)
        return join.join(code, args.pop('username'), args.pop('password'), args.pop('confirm'),
                         args.pop('posted_bundle'), **args)

    def adapter(self, rollback):
        return SimpleNamespace(modes=('isolated',), provision=Mock(
            return_value=CreatedAccount('documents', 'n1', rollback)))

    def patched(self, adapter=None, rollback=None):
        if rollback is not None:
            return patch.dict(ADAPTERS, {'documents': self.adapter(rollback)})
        return patch.dict(ADAPTERS, {'documents': adapter or ADAPTERS['documents']})

    def test_a_join_makes_the_account_saves_the_person_and_uses_up_the_code(self):
        row, code = self.invite()
        rollback, save = self.rollback, Mock()
        joined = self.run_join(code, save=save)
        save.assert_called_once()
        self.assertEqual(joined.person.email, 'alex@kotibot.invalid')
        self.assertEqual(joined.person.display_name, 'Alex Morgan')
        rollback.assert_not_called()
        with self.assertRaises(AccountError):
            invitations.find_valid(code)
        self.assertEqual(invitations.status(code)['services']['documents'], 'created')

    def test_a_refused_save_takes_the_service_accounts_back_and_returns_the_invitation(self):
        row, code = self.invite()
        rollback = self.rollback
        with self.assertRaises(AccountError):
            self.run_join(code, save=Mock(side_effect=AccountError('An account already uses that email.')))
        rollback.assert_called_once()
        self.assertEqual(invitations.find_valid(code)['id'], row['id'])

    def test_an_account_that_cannot_be_taken_back_tells_the_admin(self):
        row, code = self.invite()
        self.rollback.side_effect = RuntimeError('down')
        with self.assertRaises(AccountError) as caught:
            self.run_join(code, save=Mock(side_effect=AccountError('no')))
        self.assertEqual(caught.exception.cleanup_failures, [{'service': 'documents', 'native_id': 'n1'}])
        self.assertEqual(self.notes[0][0], 'User setup needs review')

    def test_a_bad_username_mismatched_passwords_and_bad_codes_make_nothing(self):
        row, code = self.invite()
        for kwargs in ({'username': 'someone@else.com'}, {'confirm': 'different'}, {'username': 'no'},
                       {'username': 'admin'}, {'username': 'two words'}, {'username': ''}):
            with self.assertRaises(AccountError):
                self.run_join(code, **kwargs)
        with self.assertRaises(AccountError):
            self.run_join('ZZZZZZ')
        ADAPTERS['documents'].provision.assert_not_called()
        self.assertEqual(invitations.find_valid(code)['id'], row['id'])

    def test_too_many_tries_from_one_device_are_refused(self):
        for _ in range(12):
            with self.assertRaises(AccountError):
                self.run_join('ZZZZZZ')
        with self.assertRaises(AccountError) as caught:
            self.run_join('ZZZZZZ')
        self.assertEqual(caught.exception.code, 429)

    def test_the_plan_needs_no_vault_when_the_password_manager_is_off(self):
        row, code = self.invite({'passwords': 'none'})
        self.assertEqual(join.plan(code, 'alex'), {'vault_required': False})
        with self.assertRaises(AccountError):
            join.plan(code, 'someone@else.com')

    def test_any_valid_username_can_use_a_code_and_capitals_are_folded(self):
        row, code = self.invite()
        joined = self.run_join(code, username=' Sam.Lee_2 ')
        self.assertEqual(joined.person.email, 'sam.lee_2@kotibot.invalid')
