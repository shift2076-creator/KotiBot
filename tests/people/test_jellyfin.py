import io
from types import SimpleNamespace
from unittest.mock import Mock,patch
from urllib.error import HTTPError
from subsystems.people.errors import AccountError as ValidationError
from unittest import TestCase as SimpleTestCase,TestCase
from subsystems.people.integrations.jellyfin import JellyfinAdapter
from subsystems.people.integrations.native_http import CreatedAccount,JSONClient,NativeError
from subsystems.people.services import ADAPTERS,provision


class JellyfinTests(SimpleTestCase):
    def adapter(self,responses):
        client=Mock()
        client.request.side_effect=responses
        return JellyfinAdapter('http://jellyfin:8096','test-api-key',client),client

    def test_shared_mode_creates_no_per_person_account(self):
        adapter,client=self.adapter([])
        receipt=adapter.provision(user=SimpleNamespace(display_name='Alex',role='user'),password='pw',mode='shared')
        self.assertIsNone(receipt)
        client.request.assert_not_called()

    def test_isolation_is_not_advertised_or_accepted(self):
        adapter,client=self.adapter([])
        self.assertEqual(adapter.modes,('shared',))
        with self.assertRaises(ValidationError):
            adapter.provision(user=SimpleNamespace(display_name='Alex',role='user'),password='pw',mode='isolated')
        client.request.assert_not_called()

    def test_sends_api_key_in_the_authorization_header_jellyfin_12_expects(self):
        adapter=JellyfinAdapter('http://jellyfin:8096','test-api-key')
        self.assertEqual(adapter.client.headers,{'Authorization':'MediaBrowser Token="test-api-key"'})

    def test_http_error_body_is_not_exposed(self):
        client=JSONClient('Videos','http://jellyfin:8096',{'X-Emby-Token':'DO_NOT_REPORT'})
        client.opener=Mock()
        client.opener.open.side_effect=HTTPError('http://jellyfin:8096/Users/New',403,'Forbidden',{},io.BytesIO(b'DO_NOT_REPORT'))
        with self.assertRaises(NativeError) as caught:
            client.request('POST','/Users/New',{'Password':'DO_NOT_REPORT'})
        self.assertEqual(caught.exception.status,403)
        self.assertNotIn('DO_NOT_REPORT',str(caught.exception))

    def test_credentials_cannot_be_encoded_in_upstream_url(self):
        with self.assertRaises(ValueError):
            JSONClient('Videos','http://user:password@jellyfin:8096')


class CompensationTests(SimpleTestCase):
    def test_later_service_failure_rolls_back_prior_new_native_account(self):
        rollback=Mock()
        first=SimpleNamespace(modes=('shared',),provision=Mock(return_value=CreatedAccount('videos','new-1',rollback)))
        second=SimpleNamespace(modes=('shared',),provision=Mock(side_effect=ValidationError('Unavailable.')))
        user=SimpleNamespace(service_access={'videos':'shared','music':'shared'})
        with patch.dict(ADAPTERS,{'videos':first,'music':second}):
            with self.assertRaises(ValidationError), self.assertLogs('kotibot.people.setup', level='ERROR'):provision(user,'pw')
        rollback.assert_called_once()
