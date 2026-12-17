"""Make a new person's Pocket ID account, and the one-time link where they create their passkey.

API as in Pocket ID v3.0.0 (BSD-2-Clause): users/module.go and onetimeaccess/module.go. The key is the
instance's static API key, held only in private server configuration.
"""
import re
import secrets
from urllib.parse import quote, urlencode

from ..setup_logging import event
from .native_http import CreatedAccount, JSONClient, NativeError

ISSUER = 'https://id.kotibot.app'
LINK_LIFE = '1h'


def username_for(email):
    """A name Pocket ID accepts, from the part of the email before the @."""
    name = re.sub(r'[^A-Za-z0-9_.-]', '', email.split('@', 1)[0])[:40].strip('_.-')
    return name or 'user-' + secrets.token_hex(3)


class PocketIdAccounts:
    def __init__(self, base_url, api_key, *, client_factory=JSONClient):
        if not isinstance(api_key, str) or len(api_key) < 16:
            raise ValueError('A Pocket ID API key is required.')
        self.client = client_factory('Sign-in', base_url, {'X-API-Key': api_key})

    def _find(self, email):
        """The Pocket ID account with exactly this email, or None."""
        reply = self.client.request('GET', '/api/users?' + urlencode({'search': email, 'pagination[limit]': 100}))
        rows = reply.get('data') if isinstance(reply, dict) else None
        if not isinstance(rows, list):
            raise NativeError('Sign-in')
        for row in rows:
            if str((row or {}).get('email') or '').casefold() == email.casefold():
                return row
        return None

    def _exists(self, email):
        return self._find(email) is not None

    def recovery_link(self, email):
        """A new one-time link where a person who lost their passkey makes another; None when they have no account.

        Whoever holds the link can sign in as that person, so only an Admin asks for it and the page shows it once.
        """
        found = self._find(email.strip().lower())
        if found is None:
            return None
        if not isinstance(found.get('id'), str) or not found['id']:
            raise NativeError('Sign-in', uncertain=True)
        token = self.client.request('POST', '/api/users/' + quote(found['id'], safe='') + '/one-time-access-token',
                                    {'ttl': LINK_LIFE})
        if not isinstance(token, dict) or not isinstance(token.get('token'), str) or not token['token']:
            raise NativeError('Sign-in', uncertain=True)
        return ISSUER + '/lc/' + quote(token['token'], safe='')

    def create(self, user):
        """(receipt, passkey link). (None, '') when the email already has a Pocket ID account.

        An existing account never gets a link: whoever held an invitation for that email could use it to
        sign in as its owner.
        """
        email = user.email.strip().lower()
        if self._exists(email):
            return None, ''
        name = username_for(email)
        body = {'username': name, 'email': email, 'emailVerified': True, 'firstName': user.display_name[:50],
                'lastName': '', 'displayName': user.display_name[:100], 'isAdmin': False, 'disabled': False}
        try:
            made = self.client.request('POST', '/api/users', body)
        except NativeError as error:
            if error.status not in (400, 409):
                raise
            # Another person already has that user name.
            made = self.client.request('POST', '/api/users', {**body, 'username': name + '-' + secrets.token_hex(2)})
        if not isinstance(made, dict) or not isinstance(made.get('id'), str) or not made['id']:
            raise NativeError('Sign-in', uncertain=True)
        path = '/api/users/' + quote(made['id'], safe='')
        receipt = CreatedAccount('sign-in', made['id'], lambda: self.client.request('DELETE', path))
        try:
            token = self.client.request('POST', path + '/one-time-access-token', {'ttl': LINK_LIFE})['token']
        except (NativeError, KeyError, TypeError) as error:
            event('passkey_link_failed', service='sign-in', error=error)
            return receipt, ''
        return receipt, ISSUER + '/lc/' + quote(str(token), safe='')
