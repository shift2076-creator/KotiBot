import os
import shutil
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

import bcrypt
from django.core.exceptions import ValidationError
from django.test import TestCase

from portal.integrations.radicale import RadicaleAdapter
from portal.models import User


def row(markup, key):
    return markup.split(f'data-service="{key}"', 1)[1].split('</div>', 1)[0]


class RadicaleAdapterTests(TestCase):
    """Shared writes nothing; individual adds one login and touches no other."""

    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)
        self.path = os.path.join(self.folder, 'users')
        self.existing = bcrypt.hashpw(b'Existing-passphrase-1', bcrypt.gensalt(4)).decode()
        with open(self.path, 'w', encoding='utf-8') as handle:
            handle.write(f'snx:{self.existing}\n')
        self.adapter = RadicaleAdapter(self.path)
        self.user = SimpleNamespace(email='Sam@Example.com', role='user')

    def lines(self):
        with open(self.path, encoding='utf-8') as handle:
            return handle.read().splitlines()

    def test_list_accounts_returns_login_names_without_hashes(self):
        self.assertEqual(self.adapter.list_accounts(), ['snx'])

    def test_shared_provision_writes_nothing(self):
        self.assertIsNone(self.adapter.provision(user=self.user, password='Shared-passphrase-2', mode='shared'))
        self.assertEqual(self.lines(), [f'snx:{self.existing}'])

    def test_individual_adds_one_bcrypt_login_and_rollback_removes_only_it(self):
        receipt = self.adapter.provision(user=self.user, password='Sam-passphrase-42', mode='isolated')
        first, added = self.lines()
        self.assertEqual(first, f'snx:{self.existing}')
        name, _, hashed = added.partition(':')
        self.assertEqual(name, 'sam@example.com')
        self.assertTrue(bcrypt.checkpw(b'Sam-passphrase-42', hashed.encode()))
        receipt.rollback()
        self.assertEqual(self.lines(), [f'snx:{self.existing}'])

    def test_an_existing_login_is_never_overwritten(self):
        self.adapter.provision(user=self.user, password='Sam-passphrase-42', mode='isolated')
        before = self.lines()
        with self.assertRaisesMessage(ValidationError, 'already exists'):
            self.adapter.provision(user=self.user, password='Other-passphrase-43', mode='isolated')
        self.assertEqual(self.lines(), before)

    def test_individual_is_not_offered_beside_other_hash_types(self):
        with open(self.path, 'w', encoding='utf-8') as handle:
            handle.write('snx:plain-or-md5\n')
        self.assertEqual(self.adapter.modes, ('shared',))
        with self.assertRaisesMessage(ValidationError, 'access mode'):
            self.adapter.provision(user=self.user, password='Sam-passphrase-42', mode='isolated')

    def test_an_overlong_password_is_refused_before_writing(self):
        with self.assertRaisesMessage(ValidationError, '72'):
            self.adapter.provision(user=self.user, password='x' * 73, mode='isolated')
        self.assertEqual(self.lines(), [f'snx:{self.existing}'])

    def test_missing_login_file_is_reported_not_created(self):
        os.remove(self.path)
        with self.assertRaisesMessage(ValidationError, 'missing'):
            self.adapter.list_accounts()
        self.assertFalse(os.path.exists(self.path))

    def test_radicale_row_offers_all_modes_once_configured(self):
        from portal.services import ADAPTERS
        admin = User.objects.create_user(username='admin-id', email='admin@example.com',
            password='Existing-good-password-928!', display_name='Owner', role='admin')
        self.client.force_login(admin)
        markup = self.client.get('/users/add', secure=True).content.decode()
        self.assertNotIn('value="shared"', row(markup, 'radicale'))
        with patch.dict(ADAPTERS, {'radicale': self.adapter}):
            markup = self.client.get('/users/add', secure=True).content.decode()
        self.assertIn('value="shared"', row(markup, 'radicale'))
        self.assertIn('value="none"', row(markup, 'radicale'))
        self.assertIn('value="isolated"', row(markup, 'radicale'))
