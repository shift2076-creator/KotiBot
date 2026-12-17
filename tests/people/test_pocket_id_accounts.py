from types import SimpleNamespace

from unittest import TestCase as SimpleTestCase

from subsystems.people.integrations.native_http import NativeError
from subsystems.people.integrations.pocket_id import PocketIdAccounts, username_for

USER = SimpleNamespace(email='Sam.Lee+home@Example.com', display_name='Sam Lee')


class Fake:
    def __init__(self, rows=(), taken=False, no_link=False):
        self.rows, self.taken, self.no_link, self.calls = list(rows), taken, no_link, []

    def __call__(self, service, base_url, headers):
        return self

    def request(self, method, path, data=None):
        self.calls.append((method, path.split('?')[0], data))
        if method == 'GET':
            return {'data': self.rows}
        if path == '/api/users':
            if self.taken and '-' not in data['username']:
                raise NativeError('Sign-in', status=409)
            return {'id': 'new-id'}
        if path.endswith('one-time-access-token'):
            if self.no_link:
                raise NativeError('Sign-in', status=500)
            return {'token': 'abc123'}
        return None


def accounts(fake):
    return PocketIdAccounts('http://pocket-id:1411', 'k' * 32, client_factory=fake)


class PocketIdAccountTests(SimpleTestCase):
    def test_makes_an_ordinary_account_and_a_passkey_link(self):
        fake = Fake()
        receipt, link = accounts(fake).create(USER)
        body = fake.calls[1][2]
        self.assertEqual((body['email'], body['username'], body['isAdmin'], body['emailVerified']),
                         ('sam.lee+home@example.com', 'sam.leehome', False, True))
        self.assertEqual(link, 'https://id.kotibot.app/lc/abc123')
        receipt.rollback()
        self.assertEqual(fake.calls[-1][:2], ('DELETE', '/api/users/new-id'))

    def test_an_existing_account_gets_no_link_and_no_change(self):
        fake = Fake(rows=[{'email': 'SAM.LEE+home@example.com'}])
        self.assertEqual(accounts(fake).create(USER), (None, ''))
        self.assertEqual([call[0] for call in fake.calls], ['GET'])

    def test_a_taken_user_name_gets_another(self):
        fake = Fake(taken=True)
        receipt, _ = accounts(fake).create(USER)
        self.assertEqual(receipt.native_id, 'new-id')

    def test_a_person_who_lost_their_passkey_gets_a_new_link_and_nothing_else_changes(self):
        fake = Fake(rows=[{'email': 'SAM@kotibot.invalid', 'id': 'u-9'}, {'email': 'samuel@kotibot.invalid', 'id': 'u-8'}])
        link = accounts(fake).recovery_link(' Sam@kotibot.invalid ')
        self.assertEqual(link, 'https://id.kotibot.app/lc/abc123')
        self.assertEqual([call[:2] for call in fake.calls],
                         [('GET', '/api/users'), ('POST', '/api/users/u-9/one-time-access-token')])

    def test_no_link_is_made_for_someone_without_an_account(self):
        fake = Fake(rows=[{'email': 'other@kotibot.invalid', 'id': 'u-1'}])
        self.assertIsNone(accounts(fake).recovery_link('sam@kotibot.invalid'))
        self.assertEqual([call[0] for call in fake.calls], ['GET'])

    def test_no_link_still_keeps_the_account(self):
        receipt, link = accounts(Fake(no_link=True)).create(USER)
        self.assertEqual((receipt.native_id, link), ('new-id', ''))

    def test_user_names_are_ones_pocket_id_accepts(self):
        self.assertEqual(username_for('_a.b_@x.com'), 'a.b')
        self.assertTrue(username_for('+++@x.com').startswith('user-'))
