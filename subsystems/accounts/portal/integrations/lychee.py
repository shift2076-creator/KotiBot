"""Lychee access: one shared login, or an account of the person's own.

Shared: everyone who joins signs in to the same Lychee account, so every user sees and
uploads to the same albums. The admin creates it in Lychee and saves it in the admin's vault;
joining copies that entry into each new vault. Individual: an ordinary (never administrator)
account named after the person is created for them. The provisioning token belongs to a
Lychee administrator and is held only in private server configuration.

API as in Lychee v7.12.0 (MIT): routes/api_v2.php and Admin/UserManagementController.
"""
from http.cookies import CookieError, SimpleCookie
import json
from urllib.parse import unquote
from urllib.request import ProxyHandler, Request, build_opener

from django.core.exceptions import ValidationError

from ..setup_logging import event
from .native_http import CreatedAccount, JSONClient, NativeError, NoRedirect


def _rows(result):
    rows = result.get('data', result) if isinstance(result, dict) else result
    if not isinstance(rows, list) or any(not isinstance(v, dict) for v in rows):
        raise NativeError('Photos')
    return rows


def api_token(base_url, username, password, *, opener=None):
    """This person's own Photos API token, for their KotiBot card.

    Lychee makes one only inside a signed-in browser session, so this signs in the way the page does.
    The cookies are carried by hand: they can be marked for HTTPS and this call stays on the private network.
    """
    opener = opener or build_opener(ProxyHandler({}), NoRedirect())
    cookies = {}

    def call(path, body=None):
        headers = {'Accept': 'application/json' if body is not None else 'text/html'}
        if cookies:
            headers['Cookie'] = '; '.join(f'{name}={value}' for name, value in cookies.items())
        if body is not None:
            headers['Content-Type'] = 'application/json'
            headers['X-XSRF-TOKEN'] = unquote(cookies.get('XSRF-TOKEN', ''))
        data = json.dumps(body).encode() if body is not None else None
        request = Request(base_url.rstrip('/') + path, data=data, headers=headers)
        with opener.open(request, timeout=15) as response:
            for line in response.headers.get_all('Set-Cookie') or []:
                jar = SimpleCookie()
                jar.load(line)
                cookies.update({name: item.coded_value for name, item in jar.items()})
            return response.read(256 * 1024)

    call('/')
    call('/api/v2/Auth::login', {'username': username, 'password': password})
    token = json.loads(call('/api/v2/Profile::resetToken', {}))['token']
    if not isinstance(token, str) or not token:
        raise ValueError('no token')
    return token


class LycheeAdapter:
    modes = ('shared', 'isolated')

    def __init__(self, base_url, admin_token, *, client_factory=JSONClient, token_for=api_token):
        self.token_for = token_for
        if not isinstance(admin_token, str) or not admin_token.strip():
            raise ValueError('A Photos provisioning token is required.')
        self.base_url = base_url
        self.admin_token = admin_token
        self.client_factory = client_factory

    def credential_username(self, user):
        return user.email.strip().lower()

    def _client(self, token=None):
        headers = {'Authorization': 'Bearer ' + token} if token else {}
        return self.client_factory('Photos', self.base_url, headers)

    def list_accounts(self):
        rows = _rows(self._client(self.admin_token).request('GET', '/api/v2/UserManagement'))
        return [str(row.get('username', '')) for row in rows]

    def provision(self, *, user, password, mode):
        if mode not in self.modes:
            raise ValidationError('Photos does not support that access mode.')
        if mode == 'shared':
            # One shared account serves everyone; the vault copy supplies it, so no per-person account is made.
            return None
        name = self.credential_username(user)
        # Lychee's own limit on both fields.
        if len(name.encode()) > 100 or len(password.encode()) > 100:
            raise ValidationError('Photos limits the email and password to 100 bytes.')
        if name in (value.casefold() for value in self.list_accounts()):
            # Never reset, adopt or overwrite an existing account.
            raise ValidationError('A Photos account with that email already exists.')
        client = self._client(self.admin_token)
        try:
            value = client.request('POST', '/api/v2/UserManagement', {
                'username': name, 'password': password,
                'may_upload': True, 'may_edit_own_settings': True})
        except NativeError as error:
            if error.uncertain:
                raise LycheeCleanupRequired('name:' + name) from None
            raise
        if not isinstance(value, dict) or type(value.get('id')) is not int:
            raise LycheeCleanupRequired('name:' + name)
        native_id = value['id']
        return CreatedAccount('photos', str(native_id), lambda: client.request(
            'DELETE', '/api/v2/UserManagement', {'id': native_id}), sign_in=self._sign_in(name, password))

    def _sign_in(self, name, password):
        # The account works without the card, so a failure here never fails the join.
        try:
            return ('photos-accounts', {'token': self.token_for(self.base_url, name, password)})
        except (OSError, ValueError, KeyError, TypeError, CookieError) as error:
            event('photos_card_not_connected', service='photos', error=error)
            return None


class LycheeCleanupRequired(ValidationError):
    def __init__(self, native_id):
        self.cleanup_failures = [{'service': 'photos', 'native_id': native_id}]
        super().__init__('Photos account setup failed; cleanup requires an admin.')
