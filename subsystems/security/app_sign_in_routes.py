"""Settings, App Sign-ins: a signed-in person connects their own app logins. No Pi scripts.

Each sign-in is checked against the app before it is saved. A person can only change their own. An Admin
also saves each app's shared login once, and everyone with shared access uses it with nothing to do.
"""
import base64
import json
import os
from urllib import error as urlerror
from urllib import parse as urlparse
from urllib import request as urlrequest

from flask import jsonify, request

from server_core import app_sign_ins
from subsystems.media import jukebox_shelf
from subsystems.security.portal_accounts import saved_access

TIMEOUT = 15
VALUE_LIMIT = 256
# key: the service whose Shared setting hands out the shared login.
SHARED_SERVICES = {'library': 'books', 'arcade': 'games', 'jukebox': 'music', 'photos': 'photos'}

# key: (name, credential, URL environment variable, what the person types)
APPS = {
    'library': ('Library', 'calibre-accounts', 'KOTIBOT_CALIBRE_URL', 'password'),
    'arcade': ('Arcade', 'arcade-accounts', 'KOTIBOT_ARCADE_URL', 'password'),
    'jukebox': ('Jukebox', 'jukebox-accounts', 'KOTIBOT_JUKEBOX_URL', 'password'),
    'photos': ('Photos', 'photos-accounts', 'KOTIBOT_PHOTOS_URL', 'token'),
    'documents': ('Documents', 'paperless-tokens', 'KOTIBOT_PAPERLESS_URL', 'either'),
}


class Refused(Exception):
    pass


class AdminAccount(Exception):
    """An administrator's login must not be handed to everyone."""


class _NoRedirect(urlrequest.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _send(url, *, data=None, headers=None):
    """(status, body). Redirects are not followed and proxies are not used."""
    opener = urlrequest.build_opener(urlrequest.ProxyHandler({}), _NoRedirect)
    try:
        with opener.open(urlrequest.Request(url, data=data, headers=headers or {}), timeout=TIMEOUT) as response:
            return response.status, response.read(64 * 1024)
    except urlerror.HTTPError as error:
        return error.code, b''


def verified_entry(key, base, username, secret, send=_send, *, shared=False):
    """What to store for this app once the app has accepted the sign-in."""
    accepted = True
    if key == 'library':
        token = base64.b64encode(f'{username}:{secret}'.encode()).decode()
        status, _ = send(base + '/opds/shelfindex', headers={'Authorization': 'Basic ' + token})
        entry = {'username': username, 'password': secret}
    elif key == 'arcade':
        status, _ = send(base + '/api/v1/auth/login',
                         data=urlparse.urlencode({'username': username, 'password': secret}).encode(),
                         headers={'Content-Type': 'application/x-www-form-urlencoded'})
        entry = {'username': username, 'password': secret}
    elif key == 'jukebox':
        status, body = send(base + jukebox_shelf.base_path().rstrip('/') + '/auth/login',
                            data=json.dumps({'username': username, 'password': secret}).encode(),
                            headers={'Content-Type': 'application/json'})
        if shared and status == 200 and json.loads(body or b'{}').get('isAdmin'):
            raise AdminAccount()
        entry = {'username': username, 'password': secret}
    elif key == 'photos':
        status, body = send(base + '/api/v2/Auth::user', headers={
            'Authorization': 'Bearer ' + secret, 'Accept': 'application/json', 'Content-Type': 'application/json'})
        accepted = status == 200 and bool(json.loads(body or b'{}').get('username'))
        entry = {'token': secret}
    elif not username:
        # Someone who signs in to Paperless with Pocket ID has no password there, only an API token.
        status, _ = send(base + '/api/documents/?page_size=1',
                         headers={'Authorization': 'Token ' + secret, 'Accept': 'application/json'})
        entry = secret
    else:
        # Paperless hands back the person's API token; the password is not kept.
        status, body = send(base + '/api/token/',
                            data=json.dumps({'username': username, 'password': secret}).encode(),
                            headers={'Content-Type': 'application/json', 'Accept': 'application/json'})
        entry = str(json.loads(body or b'{}').get('token') or '') if status == 200 else ''
        accepted = bool(entry)
    if status in (400, 401, 403) or (status == 200 and not accepted):
        raise Refused()
    if status != 200:
        raise OSError('unexpected answer')
    return entry


def register_app_sign_in_routes(app, security, *, path, send=_send):
    def sharers(credential):
        key = next((key for key, app_row in APPS.items() if app_row[1] == credential), '')
        service = SHARED_SERVICES.get(key)
        if not service:
            return []
        return [email for email, record in security.dashboard_users().items()
                if saved_access(record.get('service_access')).get(service) == 'shared']

    app_sign_ins.configure(path, sharers)
    security.user_removed.append(app_sign_ins.forget)

    def person():
        return security.dashboard_session_email()

    def refused(error, status):
        return jsonify({'ok': False, 'error': error}), status

    def is_admin():
        return security.dashboard_session_role() == 'admin'

    def row(key, name, kind, entry, **extra):
        return {'key': key, 'name': name, 'kind': kind, 'connected': entry is not None,
                'username': entry.get('username', '') if isinstance(entry, dict) else '', **extra}

    def listing(email):
        rows, shared = [], []
        access = saved_access((security.dashboard_users().get(email) or {}).get('service_access'))
        for key, (name, credential, variable, kind) in APPS.items():
            if not os.environ.get(variable):
                continue
            entry = app_sign_ins.connected(credential, email)
            common = app_sign_ins.shared(credential)
            given = entry is None and common is not None and access.get(SHARED_SERVICES.get(key)) == 'shared'
            rows.append(row(key, name, kind, entry, given=given))
            if key in SHARED_SERVICES and is_admin():
                shared.append(row(key, name, kind, common))
        return jsonify({'ok': True, 'apps': rows, 'shared': shared})

    @app.get('/api/app-sign-ins')
    def app_sign_in_list():
        email = person()
        return listing(email) if email else refused('account_required', 403)

    @app.post('/api/app-sign-ins/<key>')
    def app_sign_in_save(key):
        email = person()
        if not email:
            return refused('account_required', 403)
        base = str(os.environ.get(APPS[key][2]) or '').rstrip('/') if key in APPS else ''
        if not base:
            return refused('unknown_app', 404)
        data = request.get_json(silent=True) or {}
        _, credential, _, kind = APPS[key]
        common = bool(data.get('shared'))
        if common and (key not in SHARED_SERVICES or not is_admin()):
            return refused('not_allowed', 403)

        def save(entry):
            if common:
                app_sign_ins.store_shared(credential, entry)
            else:
                app_sign_ins.store(credential, email, entry)

        if data.get('remove'):
            save(None)
            return listing(email)
        username, secret = str(data.get('username') or '').strip(), str(data.get('secret') or '')
        if not secret or (kind == 'password' and not username) or ':' in username \
                or max(len(username), len(secret)) > VALUE_LIMIT \
                or any(c in username + secret for c in '\r\n\x00'):
            return refused('sign_in_incomplete', 400)
        if security._rate_limit(f'app-sign-in:{email}', 10, 300):
            return refused('too_many_attempts', 429)
        try:
            entry = verified_entry(key, base, username, secret, send, shared=common)
        except AdminAccount:
            return refused('administrator_login', 400)
        except Refused:
            return refused('sign_in_refused', 400)
        except (OSError, ValueError, AttributeError):
            return refused('app_unreachable', 502)
        save(entry)
        security.audit('app_sign_in_connected', status=200, email=email, app=key, shared=common)
        return listing(email)
