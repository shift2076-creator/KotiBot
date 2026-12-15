import json
import tempfile
from pathlib import Path
from unittest.mock import patch

from django.test import TestCase, override_settings
from django.utils import timezone

from portal import bridge
from portal.models import Invitation
from portal.runtime import PUBLIC_URLS, credential_plan
from portal.services import ADAPTERS
from portal.enrollment import enrollment_user

SEALED = '2.' + 'A' * 22 + '==|' + 'B' * 43 + '=|' + 'C' * 43 + '='
KEY = 'k' * 40


class _Music:
    modes = ('shared', 'isolated')

    def credential_username(self, user):
        return user.email


class BridgeTests(TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        Path(folder.name, 'bridge.key').write_text(KEY + '\n')
        settings = override_settings(PIVAULT_NOTIFICATION_ROOT=folder.name)
        settings.enable()
        self.addCleanup(settings.disable)

    def send(self, body=None, key=KEY):
        headers = {'HTTP_AUTHORIZATION': 'Bearer ' + key}
        if body is None:
            return self.client.get('/users/api/invite', secure=True, **headers)
        return self.client.post('/users/api/invite', json.dumps(body), content_type='application/json',
                                secure=True, **headers)

    def test_nothing_is_answered_without_the_key(self):
        self.assertEqual(self.send(key='x' * 40).status_code, 403)
        self.assertEqual(self.client.get('/users/api/invite', secure=True).status_code, 403)
        self.assertEqual(self.send({'name': 'Alex', 'services': {}}, key='').status_code, 403)
        self.assertEqual(Invitation.objects.count(), 0)

    def test_it_says_what_each_service_can_give(self):
        with patch.dict(ADAPTERS, {'music': _Music()}, clear=True):
            modes = self.send().json()['modes']
        self.assertEqual(modes['books'], ['shared', 'isolated'])
        self.assertEqual(modes['games'], ['shared'])
        self.assertEqual(modes['music'], ['shared', 'isolated'])
        self.assertEqual(modes['documents'], [])

    def test_only_the_logins_kotibot_sealed_are_copied(self):
        with patch.dict(ADAPTERS, {'music': _Music()}, clear=True):
            response = self.send({'name': 'Alex', 'services': {'music': 'shared', 'games': 'shared', 'books': 'isolated'},
                                  'sealed': SEALED, 'key': 's' * 43, 'shared_keys': ['games']})
            self.assertEqual(response.status_code, 200, response.content)
            invitation = Invitation.objects.get()
            user = enrollment_user(invitation, 'alex@example.com')
            with patch.dict(PUBLIC_URLS, {'music': 'https://music.example/'}):
                plan = credential_plan(user, invitation.shared_keys)
        self.assertEqual(invitation.shared_keys, ['games'])
        self.assertEqual(user.service_access['books'], 'isolated')
        self.assertIn('games', plan)
        self.assertNotIn('music', plan)
        self.assertEqual(set(response.json()), {'code', 'join_url', 'qr', 'minutes'})
        self.assertNotIn('s' * 43, response.content.decode())

    def test_the_qr_link_keeps_the_code_and_key_after_the_hash(self):
        with patch.object(bridge.qrcode, 'make', wraps=bridge.qrcode.make) as made:
            code = self.send({'name': 'Alex B', 'services': {}, 'sealed': '', 'key': '', 'shared_keys': []}).json()['code']
        link = made.call_args.args[0]
        self.assertTrue(link.endswith('/join#c=' + code + '&n=Alex%20B'), link)

    def test_the_qr_link_no_longer_carries_the_key_and_the_invitation_keeps_it(self):
        with patch.dict(ADAPTERS, {'music': _Music()}, clear=True), \
                patch.object(bridge.qrcode, 'make', wraps=bridge.qrcode.make) as made:
            response = self.send({'name': 'Alex', 'services': {'games': 'shared'}, 'sealed': SEALED,
                                  'key': 's' * 43, 'shared_keys': ['games']})
        self.assertEqual(response.status_code, 200, response.content)
        self.assertNotIn('s' * 43, made.call_args.args[0])
        self.assertEqual(Invitation.objects.get().shared_secret, 's' * 43)
        self.assertEqual(len(response.json()['code']), 6)

    def test_an_invitation_without_shared_logins_keeps_no_key(self):
        self.send({'name': 'Alex', 'services': {}, 'sealed': '', 'key': '', 'shared_keys': []})
        self.assertEqual(Invitation.objects.get().shared_secret, '')

    def test_bad_shared_logins_are_refused(self):
        for extra in ({'shared_keys': ['games']}, {'shared_keys': ['nope'], 'sealed': SEALED},
                      {'shared_keys': ['games'], 'sealed': SEALED, 'key': 'short'}):
            self.assertEqual(self.send({'name': 'Alex', 'services': {}, **extra}).status_code, 400, extra)
        self.assertEqual(Invitation.objects.count(), 0)

    def test_the_invited_address_and_role_are_kept_and_the_qr_carries_the_address(self):
        with patch.object(bridge.qrcode, 'make', wraps=bridge.qrcode.make) as made:
            response = self.send({'name': 'Alex', 'email': 'Alex@Example.com', 'role': 'admin', 'services': {},
                                  'sealed': '', 'key': '', 'shared_keys': []})
        self.assertEqual(response.status_code, 200, response.content)
        invitation = Invitation.objects.get()
        self.assertEqual((invitation.email, invitation.role), ('alex@example.com', 'admin'))
        self.assertTrue(made.call_args.args[0].endswith('&e=alex%40example.com'))

    def test_a_bad_address_or_role_is_refused(self):
        for extra in ({'email': 'nobody'}, {'role': 'root'}):
            self.assertEqual(self.send({'name': 'Alex', 'services': {}, 'shared_keys': [], **extra}).status_code, 400, extra)
        self.assertEqual(Invitation.objects.count(), 0)

    def test_cancelling_ends_the_invitation_and_drops_its_key(self):
        with patch.dict(ADAPTERS, {'music': _Music()}, clear=True):
            code = self.send({'name': 'Alex', 'services': {'games': 'shared'}, 'sealed': SEALED,
                              'key': 's' * 43, 'shared_keys': ['games']}).json()['code']
        self.assertEqual(self.send({'cancel': code.lower()}).status_code, 200)
        invitation = Invitation.objects.get()
        self.assertEqual((invitation.shared_sealed, invitation.shared_secret), ('', ''))
        self.assertLessEqual(invitation.expires_at, timezone.now())
        self.assertEqual(self.send({'cancel': code}).status_code, 400)

    def test_status_lists_each_service_account_and_follows_the_join(self):
        from portal.invitations import record_progress
        with patch.dict(ADAPTERS, {'music': _Music()}, clear=True):
            code = self.send({'name': 'Alex', 'services': {'music': 'shared', 'games': 'none'},
                              'shared_keys': []}).json()['code']
        first = self.send({'status': code.lower()}).json()
        self.assertEqual(first, {'state': 'open', 'services': {'music': 'waiting'}})
        invitation = Invitation.objects.get()
        record_progress(invitation.pk, 'music', 'created')
        record_progress(invitation.pk, 'music', 'failed')
        self.assertEqual(self.send({'status': code}).json()['services'], {'music': 'failed'})
        Invitation.objects.update(used_at=timezone.now())
        self.assertEqual(self.send({'status': code}).json()['state'], 'joined')

    def test_status_of_an_unknown_or_cancelled_invitation(self):
        self.assertEqual(self.send({'status': 'ZZZZZZ'}).status_code, 400)
        code = self.send({'name': 'Alex', 'services': {}, 'shared_keys': []}).json()['code']
        self.send({'cancel': code})
        self.assertEqual(self.send({'status': code}).json()['state'], 'ended')
