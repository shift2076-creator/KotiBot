"""Lychee access: one shared login, or an account of the person's own.

Shared: everyone who joins signs in to the same Lychee account, so every user sees and
uploads to the same albums. The admin creates it in Lychee and saves it in the admin's vault;
joining copies that entry into each new vault. Individual: an ordinary (never administrator)
account named after the person is created for them. The provisioning token belongs to a
Lychee administrator and is held only in private server configuration.

API as in Lychee v7.12.0 (MIT): routes/api_v2.php and Admin/UserManagementController.
"""
from django.core.exceptions import ValidationError

from .native_http import CreatedAccount, JSONClient, NativeError


def _rows(result):
    rows = result.get('data', result) if isinstance(result, dict) else result
    if not isinstance(rows, list) or any(not isinstance(v, dict) for v in rows):
        raise NativeError('Photos')
    return rows


class LycheeAdapter:
    modes = ('shared', 'isolated')

    def __init__(self, base_url, admin_token, *, client_factory=JSONClient):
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
            'DELETE', '/api/v2/UserManagement', {'id': native_id}))


class LycheeCleanupRequired(ValidationError):
    def __init__(self, native_id):
        self.cleanup_failures = [{'service': 'photos', 'native_id': native_id}]
        super().__init__('Photos account setup failed; cleanup requires an admin.')
