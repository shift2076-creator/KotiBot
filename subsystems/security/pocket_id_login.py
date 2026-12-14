"""Sign in to KotiBot with Pocket ID (OpenID Connect, authorization code with PKCE).

Off until the installer writes the `pocket-id-client` credential. Email and password sign-in is unchanged.
Only an existing, active KotiBot account with the same verified email is signed in; nothing is created here.

The ID token comes straight from the provider's token endpoint over verified TLS, in answer to our client
secret, so its issuer, audience, expiry and nonce are checked and its signature is not
(OpenID Connect Core 1.0, section 3.1.3.7, rule 6).
"""
import base64
import hashlib
import hmac
import json
import secrets
from threading import Lock
import time
from urllib import parse as urlparse
from urllib import request as urlrequest

from flask import Response, redirect, request, url_for

from server_core.credentials import CredentialMissingError, read_text_credential

CREDENTIAL = 'pocket-id-client'
START_PATH = '/auth/pocket-id/start'
CALLBACK_PATH = '/auth/pocket-id/callback'
STATE_COOKIE = 'kotibot_pocket_id'
PENDING_SECONDS = 600
PENDING_LIMIT = 200


def _fetch(url, form=None):
    data = urlparse.urlencode(form).encode() if form is not None else None
    req = urlrequest.Request(url, data=data, headers={'Accept': 'application/json'})
    with urlrequest.urlopen(req, timeout=15) as response:
        return json.loads(response.read(64 * 1024))


def parse_client(text):
    """The client settings, or None when the credential does not hold a usable one."""
    try:
        data = json.loads(text)
        client = {key: str(data[key]) for key in ('issuer', 'client_id', 'client_secret')}
    except (ValueError, KeyError, TypeError):
        return None
    if not client['issuer'].startswith('https://') or not all(client.values()):
        return None
    client['issuer'] = client['issuer'].rstrip('/')
    return client


def claims(id_token):
    part = id_token.split('.')[1]
    return json.loads(base64.urlsafe_b64decode(part + '=' * (-len(part) % 4)))


def accepted_email(token, client, nonce, now):
    """The verified email in an ID token meant for this sign-in, or ''."""
    try:
        value = claims(token)
        audience = value['aud'] if isinstance(value['aud'], list) else [value['aud']]
        if (value['iss'] != client['issuer'] or client['client_id'] not in audience
                or int(value['exp']) <= now or not hmac.compare_digest(str(value['nonce']), nonce)
                or value.get('email_verified') is not True):
            return ''
        return str(value['email']).strip().lower()
    except (ValueError, KeyError, TypeError, IndexError):
        return ''


class Refused(Exception):
    def __init__(self, reason, status=401):
        super().__init__(reason)
        self.reason, self.status = reason, status


class PocketIdLogin:
    def __init__(self, security, *, read=read_text_credential, fetch=_fetch, clock=time.time):
        self.security, self.read, self.fetch, self.clock = security, read, fetch, clock
        self.pending = {}
        self.lock = Lock()

    def client(self):
        try:
            return parse_client(self.read(CREDENTIAL))
        except (CredentialMissingError, RuntimeError, OSError):
            return None

    def origin(self):
        """The configured dashboard origin this request came in on. The provider returns there."""
        host = str(request.host or '').lower()
        for scheme, name, port in self.security.config.allowed_origins:
            address = name if port == 443 else f'{name}:{port}'
            if scheme == 'https' and host == address:
                return 'https://' + address
        return ''

    def endpoints(self, client):
        found = self.fetch(client['issuer'] + '/.well-known/openid-configuration')
        if str(found.get('issuer', '')).rstrip('/') != client['issuer']:
            raise ValueError('issuer mismatch')
        ends = (found['authorization_endpoint'], found['token_endpoint'])
        if not all(str(end).startswith(client['issuer'] + '/') for end in ends):
            raise ValueError('endpoint outside the issuer')
        return ends

    def failed(self, reason, status=401):
        self.security.audit('pocket_id_login_failed', status=status, reason=reason)
        response = redirect(url_for('dashboard', login_error='sso'), code=303)
        response.delete_cookie(STATE_COOKIE, path='/auth/pocket-id')
        return response

    def start(self):
        try:
            return self.authorize_redirect(self.origin(), CALLBACK_PATH, STATE_COOKIE, '/auth/pocket-id')
        except Refused as refused:
            return self.failed(refused.reason, refused.status)

    def authorize_redirect(self, origin, callback_path, cookie_name, cookie_path):
        """Send the browser to Pocket ID, to come back to callback_path on origin."""
        client = self.client()
        if not client or not origin:
            raise Refused('unavailable', 404)
        if self.security._rate_limit(f'pocket-id:{self.security.client_ip()}', 20, 300):
            raise Refused('rate_limited', 429)
        try:
            authorize, _ = self.endpoints(client)
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            raise Refused('provider_unreachable', 502) from None
        state, nonce, verifier = (secrets.token_urlsafe(32) for _ in range(3))
        now = self.clock()
        with self.lock:
            for key in [key for key, item in self.pending.items() if item['expires'] <= now]:
                del self.pending[key]
            while len(self.pending) >= PENDING_LIMIT:
                del self.pending[next(iter(self.pending))]
            self.pending[state] = {'nonce': nonce, 'verifier': verifier, 'redirect_uri': origin + callback_path,
                                   'expires': now + PENDING_SECONDS}
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b'=').decode()
        response = redirect(authorize + '?' + urlparse.urlencode({
            'response_type': 'code', 'client_id': client['client_id'], 'redirect_uri': origin + callback_path,
            'scope': 'openid email profile', 'state': state, 'nonce': nonce,
            'code_challenge': challenge, 'code_challenge_method': 'S256'}), code=303)
        # Lax: it must come back on the provider's redirect, which starts on another site.
        response.set_cookie(cookie_name, state, max_age=PENDING_SECONDS, httponly=True, secure=True,
                            samesite='Lax', path=cookie_path)
        return response

    def returned_email(self, callback_path, cookie_name):
        """The verified email Pocket ID sent back to callback_path."""
        state = str(request.args.get('state') or '')
        cookie = str(request.cookies.get(cookie_name) or '')
        if not state or not cookie or not hmac.compare_digest(state.encode(), cookie.encode()):
            raise Refused('state_mismatch')
        with self.lock:
            item = self.pending.pop(state, None)
        client, code = self.client(), str(request.args.get('code') or '')
        if (not item or item['expires'] <= self.clock() or not client or not code
                or not item['redirect_uri'].endswith(callback_path)):
            raise Refused('expired_or_refused')
        try:
            _, token_url = self.endpoints(client)
            reply = self.fetch(token_url, {
                'grant_type': 'authorization_code', 'code': code, 'code_verifier': item['verifier'],
                'redirect_uri': item['redirect_uri'], 'client_id': client['client_id'],
                'client_secret': client['client_secret']})
            email = accepted_email(str(reply['id_token']), client, item['nonce'], self.clock())
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            raise Refused('token_exchange') from None
        if not email or email not in self.security.dashboard_users():
            raise Refused('no_matching_account')
        return email

    def callback(self):
        try:
            email = self.returned_email(CALLBACK_PATH, STATE_COOKIE)
        except Refused as refused:
            return self.failed(refused.reason, refused.status)
        # The session cookie is SameSite=Strict, so it is not sent on a redirect that started at the provider.
        # A page that moves on by itself makes the next request same-site.
        response = Response('<!doctype html><meta charset="utf-8"><meta http-equiv="refresh" content="0;url=/">'
                            '<title>KotiBot</title><a href="/">Continue</a>', mimetype='text/html')
        response.headers['Cache-Control'] = 'no-store'
        response.delete_cookie(STATE_COOKIE, path='/auth/pocket-id')
        self.security.set_dashboard_cookie(response, email)
        self.security.audit('dashboard_login_succeeded', status=200, email=email, method='pocket_id')
        return response


def register_pocket_id_login(app, security, **options):
    login = PocketIdLogin(security, **options)
    app.add_url_rule(START_PATH, 'pocket_id_start', login.start, methods=['GET'])
    app.add_url_rule(CALLBACK_PATH, 'pocket_id_callback', login.callback, methods=['GET'])
    app.extensions['kotibot_pocket_id'] = login
    return login
