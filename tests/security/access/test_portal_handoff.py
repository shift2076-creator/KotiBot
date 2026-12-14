import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from server_core import app_sign_ins
from subsystems.security.portal_handoff import take

HASH = 'pbkdf2_sha256$1000$salt$aGFzaA=='


class FakeSecurity:
    def __init__(self):
        self.state = {'dashboard_users': {}}

    def import_portal_accounts(self, rows):
        email = rows[0]['email']
        if email in self.state['dashboard_users']:
            return {'imported': [], 'skipped': rows}
        self.state['dashboard_users'][email] = rows[0]
        return {'imported': [email], 'skipped': []}

    def audit(self, *args, **kwargs):
        pass


class PortalHandoffTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(app_sign_ins.configure, None)
        app_sign_ins.configure(Path(folder.name, 'private', 'accounts.json'))
        self.inbox = Path(folder.name, 'handoff')
        self.inbox.mkdir()
        patch = mock.patch.dict(os.environ, {'KOTIBOT_PIVAULT_NOTIFICATIONS': folder.name,
                                             'KOTIBOT_CREDENTIALS_DIR': ''})
        patch.start()
        self.addCleanup(patch.stop)
        self.security = FakeSecurity()

    def drop(self, sign_ins):
        path = self.inbox / 'one.json'
        path.write_text(json.dumps({'account': {'email': 'a@example.com', 'password_hash': HASH},
                                    'sign_ins': sign_ins}))
        return path

    def test_takes_the_account_and_its_sign_ins_once(self):
        path = self.drop({'paperless-tokens': 'token-one', 'tapo-password': 'no'})
        take(self.security)
        self.assertFalse(path.exists())
        self.assertIn('a@example.com', self.security.state['dashboard_users'])
        self.assertEqual(app_sign_ins.connected('paperless-tokens', 'a@example.com'), 'token-one')
        self.assertIsNone(app_sign_ins.connected('tapo-password', 'a@example.com'))

    def test_takes_a_photos_token(self):
        self.drop({'photos-accounts': {'token': 'own-token'}})
        take(self.security)
        self.assertEqual(app_sign_ins.connected('photos-accounts', 'a@example.com'), {'token': 'own-token'})

    def test_a_sign_in_the_person_already_has_is_kept(self):
        app_sign_ins.store('paperless-tokens', 'a@example.com', 'mine')
        self.drop({'paperless-tokens': 'other'})
        take(self.security)
        self.assertEqual(app_sign_ins.connected('paperless-tokens', 'a@example.com'), 'mine')

    def test_an_unreadable_file_is_removed(self):
        path = self.inbox / 'bad.json'
        path.write_text('not json')
        with self.assertLogs('subsystems.security.portal_handoff', level='WARNING'):
            take(self.security)
        self.assertFalse(path.exists())


if __name__ == '__main__':
    unittest.main()
