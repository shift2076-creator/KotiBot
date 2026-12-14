from types import SimpleNamespace
from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.test import TestCase

from portal.integrations.lychee import LycheeAdapter, api_token
from portal.integrations.native_http import NativeError
from portal.models import User

TOKEN = 'admin-token-for-tests'


class FakeLychee:
    """Stands in for Lychee's admin API. Records every call and its bearer token."""

    def __init__(self, rows=None, fail=False, create=None):
        self.create = {'id': 7} if create is None else create
        self.sent = []
        self.rows = [dict(r) for r in (rows or [])]
        self.fail = fail
        self.calls = []

    def factory(self):
        fake = self

        class Client:
            def __init__(self, service, base_url, headers=None):
                self.headers = dict(headers or {})

            def request(self, method, path, data=None):
                fake.calls.append((method, path, self.headers.get('Authorization')))
                if fake.fail:
                    raise NativeError('Photos')
                if method != 'GET':
                    fake.sent.append(data)
                    return fake.create if method == 'POST' else None
                return {'data': [dict(r) for r in fake.rows]}

        return Client


class LycheeAdapterTests(TestCase):
    """Shared creates nothing; individual creates one ordinary account and never touches another."""

    def setUp(self):
        self.fake = FakeLychee(rows=[{'id': 1, 'username': 'shared-photos@example.com', 'may_administrate': False}])
        self.adapter = LycheeAdapter('https://photos.example', TOKEN, client_factory=self.fake.factory(),
                                     token_for=lambda base, name, password: 'own-token')
        self.user = SimpleNamespace(email='Sam@Example.com', display_name='Sam', role='user')

    def test_list_accounts_uses_the_admin_token_and_returns_usernames(self):
        self.assertEqual(self.adapter.list_accounts(), ['shared-photos@example.com'])
        self.assertEqual(self.fake.calls, [('GET', '/api/v2/UserManagement', 'Bearer ' + TOKEN)])

    def test_shared_provision_creates_no_account(self):
        self.assertIsNone(self.adapter.provision(user=self.user, password='Sam-passphrase-42', mode='shared'))
        self.assertEqual(self.fake.calls, [])

    def test_individual_creates_an_ordinary_account_and_rollback_deletes_only_it(self):
        receipt = self.adapter.provision(user=self.user, password='Sam-passphrase-42', mode='isolated')
        self.assertEqual(self.fake.sent, [{'username': 'sam@example.com', 'password': 'Sam-passphrase-42',
                                           'may_upload': True, 'may_edit_own_settings': True}])
        receipt.rollback()
        self.assertEqual(self.fake.calls[-1][:2], ('DELETE', '/api/v2/UserManagement'))
        self.assertEqual(self.fake.sent[-1], {'id': 7})

    def test_their_card_gets_their_own_token(self):
        receipt = self.adapter.provision(user=self.user, password='Sam-passphrase-42', mode='isolated')
        self.assertEqual(receipt.sign_in, ('photos-accounts', {'token': 'own-token'}))

    def test_a_token_failure_never_fails_the_join(self):
        def refuse(*args):
            raise OSError('down')
        self.adapter.token_for = refuse
        receipt = self.adapter.provision(user=self.user, password='Sam-passphrase-42', mode='isolated')
        self.assertIsNone(receipt.sign_in)

    def test_the_token_is_made_inside_a_signed_in_session(self):
        seen = []

        class Reply:
            def __init__(self, cookies, body):
                self.headers = SimpleNamespace(get_all=lambda name: cookies)
                self.body = body

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self, size):
                return self.body

        replies = iter([Reply(['XSRF-TOKEN=a%3D; Secure', 'lychee_session=one; Secure'], b''),
                        Reply(['lychee_session=two; Secure'], b''), Reply([], b'{"token": "own-token"}')])

        def open_(request, timeout):
            seen.append((request.full_url, dict(request.header_items())))
            return next(replies)

        opener = SimpleNamespace(open=open_)
        self.assertEqual(api_token('http://lychee:8000', 'sam@example.com', 'pw', opener=opener), 'own-token')
        self.assertEqual([url.rsplit('/', 1)[1] for url, _ in seen], ['', 'Auth::login', 'Profile::resetToken'])
        self.assertEqual(seen[1][1]['X-xsrf-token'], 'a=')
        self.assertIn('lychee_session=two', seen[2][1]['Cookie'])

    def test_an_existing_account_is_never_adopted(self):
        self.fake.rows.append({'id': 2, 'username': 'Sam@Example.com'})
        with self.assertRaisesMessage(ValidationError, 'already exists'):
            self.adapter.provision(user=self.user, password='Sam-passphrase-42', mode='isolated')
        self.assertEqual(self.fake.sent, [])

    def test_an_unreadable_create_answer_asks_for_cleanup(self):
        self.fake.create = {'unexpected': True}
        with self.assertRaisesMessage(ValidationError, 'cleanup'):
            self.adapter.provision(user=self.user, password='Sam-passphrase-42', mode='isolated')

    def test_an_overlong_password_is_refused_before_any_call(self):
        with self.assertRaisesMessage(ValidationError, '100'):
            self.adapter.provision(user=self.user, password='x' * 101, mode='isolated')
        self.assertEqual(self.fake.calls, [])

    def test_unreadable_account_list_is_reported(self):
        self.fake.fail = True
        with self.assertRaises(NativeError):
            self.adapter.list_accounts()

    def test_photos_row_offers_all_modes_once_configured(self):
        from portal.services import ADAPTERS
        admin = User.objects.create_user(username='admin-id', email='admin@example.com',
            password='Existing-good-password-928!', display_name='Owner', role='admin')
        self.client.force_login(admin)
        with patch.dict(ADAPTERS, {'photos': self.adapter}):
            markup = self.client.get('/users/add', secure=True).content.decode()
        row = markup.split('data-service="photos"', 1)[1].split('</div>', 1)[0]
        self.assertIn('value="shared"', row)
        self.assertIn('value="isolated"', row)
