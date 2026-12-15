"""Settings, Add User: an Admin invites someone without leaving KotiBot.

KotiBot makes the invitation itself (subsystems/people) and seals the shared logins it already holds, so the
Admin types no password. A server not yet updated still asks the old Users portal.
"""
import base64
import json
import logging
import os
from pathlib import Path
import re
import secrets
import ssl
from urllib import error as urlerror
from urllib import request as urlrequest

from cryptography.hazmat.primitives import hashes, hmac, padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from flask import jsonify, request

from server_core import app_sign_ins
from subsystems.media import library_accounts

LOGGER = logging.getLogger(__name__)
TIMEOUT = 30
KEY_FILE = 'bridge.key'
NAME_LIMIT = 50
# portal service: (credential holding its shared login, its web address, name in the new person's vault)
SHARED = {
    'books': ('calibre-accounts', 'library', 'Library'),
    'games': ('arcade-accounts', 'arcade', 'Arcade'),
    'music': ('jukebox-accounts', 'music', 'Jukebox'),
}
# Services a person can be given, and their names. Passwords is always their own.
SERVICES = {'games': 'Arcade', 'documents': 'Documents', 'music': 'Jukebox', 'books': 'Library',
            'photos': 'Photos', 'videos': 'Theater', 'wiki': 'Wiki'}
# KotiBot's own two pages: Shared turns one on, No access leaves it off. The portal never hears about them.
HOME = {'kotibot_controls': 'Smart Home Controls', 'kotibot_monitor': 'Smart Home Monitor'}
# KotiBot's own Contacts: Individual or No access, kept by KotiBot and never sent to the portal.
OWN = {'contacts': 'Contacts'}
# The Add User list: key, title, and the app behind it, in the order the page shows them.
ROWS = (('games', 'Arcade', 'RetroAssembly'), ('music', 'Jukebox', 'Navidrome'), ('books', 'Library', 'Calibre-Web'),
        ('videos', 'Theater', 'Jellyfin'), ('contacts', 'Contacts', 'KotiBot'), ('documents', 'Documents', 'Paperless'),
        ('passwords', 'Password Manager', 'Vaultwarden'), ('photos', 'Photos', 'Lychee'), ('wiki', 'Wiki', 'Kiwix'),
        ('kotibot_controls', 'Controls', 'KotiBot'), ('kotibot_monitor', 'Monitor', 'KotiBot'))


class PortalError(Exception):
    pass


def bridge_key(folder):
    """The key both containers read, made once."""
    path = Path(folder) / KEY_FILE
    try:
        handle = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    except FileExistsError:
        pass
    else:
        with os.fdopen(handle, 'w') as stream:
            stream.write(secrets.token_urlsafe(32) + '\n')
    return path.read_text(encoding='utf-8').strip()


def _b64(value):
    return base64.b64encode(value).decode()


def seal(entries, secret):
    """The sealed format the Join page opens (static/portal/vault-crypto.js). ``secret`` is 32 random bytes."""
    def mac(key, value):
        worker = hmac.HMAC(key, hashes.SHA256())
        worker.update(value)
        return worker.finalize()

    encrypt_key, mac_key = mac(secret, b'enc\x01'), mac(secret, b'mac\x01')
    padder = padding.PKCS7(128).padder()
    plain = padder.update(json.dumps(entries).encode()) + padder.finalize()
    iv = os.urandom(16)
    worker = Cipher(algorithms.AES(encrypt_key), modes.CBC(iv)).encryptor()
    sealed = worker.update(plain) + worker.finalize()
    return f'2.{_b64(iv)}|{_b64(sealed)}|{_b64(mac(mac_key, iv + sealed))}'


def call_portal(body=None):
    """GET what can be offered, or POST one invitation. Inside KotiBot once the people folder is set up."""
    if os.environ.get('KOTIBOT_PEOPLE_FOLDER'):
        from subsystems.people import bridge
        from subsystems.people.errors import AccountError
        from subsystems.security.join_routes import join_url
        try:
            return bridge.handle(body, join_url())
        except AccountError as error:
            raise PortalError(' '.join(error.messages)) from None
        except (OSError, RuntimeError):
            LOGGER.warning('The invitation file could not be used')
            raise PortalError('') from None
    folder = os.environ.get('KOTIBOT_PIVAULT_NOTIFICATIONS') or ''
    base = (os.environ.get('KOTIBOT_PORTAL_URL') or 'https://192.168.4.90').rstrip('/')
    try:
        key = bridge_key(folder)
        context = ssl.create_default_context(cafile=os.environ.get('KOTIBOT_PIVAULT_ROOT_CERT') or None)
        opener = urlrequest.build_opener(urlrequest.ProxyHandler({}), urlrequest.HTTPSHandler(context=context))
        asked = urlrequest.Request(
            base + '/users/api/invite', data=json.dumps(body).encode() if body is not None else None,
            headers={'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json'})
        with opener.open(asked, timeout=TIMEOUT) as response:
            return json.loads(response.read(512 * 1024))
    except urlerror.HTTPError as error:
        try:
            said = str(json.loads(error.read(4096)).get('error') or '')
        except (ValueError, OSError, AttributeError):
            said = ''
        raise PortalError(said if error.code == 400 else '') from None
    except (OSError, ValueError):
        LOGGER.warning('The Users portal did not answer')
        raise PortalError('') from None


def addresses():
    """Web addresses as the Services page has them now."""
    found = {'library': 'library', 'arcade': 'arcade', 'music': 'music'}
    path = Path(os.environ.get('KOTIBOT_JOBS_DIR') or '/nonexistent') / '.runs' / 'services.json'
    try:
        seen = json.loads(path.read_text(encoding='utf-8')).get('services') or {}
        arcade = str((seen.get('arcade') or {}).get('name') or '')
        if arcade:
            found['arcade'] = arcade
    except (OSError, ValueError, AttributeError):
        pass
    return found


def shared_entries(access, is_admin=library_accounts.is_admin):
    """The shared logins to copy into the new person's vault, and the services that have none to copy."""
    entries, missing, names = {}, [], addresses()
    for service, mode in access.items():
        if mode != 'shared' or service not in ('books', 'games', 'music', 'photos'):
            continue
        row = SHARED.get(service)
        login = app_sign_ins.shared(row[0]) if row else None
        if not login or not login.get('username') or not login.get('password'):
            missing.append(SERVICES[service])
            continue
        # A Library administrator must never be copied to someone else.
        if service == 'books' and is_admin(login['username'], login['password']) is not False:
            missing.append(SERVICES[service])
            continue
        entries[service] = {'name': row[2], 'username': login['username'], 'password': login['password'],
                            'uri': f'https://{names[row[1]]}.kotibot.lan'}
    return entries, missing


def register_invite_routes(app, security, *, portal=call_portal, is_admin=library_accounts.is_admin):
    def refused(message, status):
        return jsonify({'ok': False, 'error': message}), status

    def admin():
        return security.dashboard_session_role() == 'admin'

    @app.get('/api/invite')
    def invite_choices():
        if not admin():
            return refused('Only an Admin can add people.', 403)
        try:
            offered = portal()['modes']
        except (PortalError, KeyError, TypeError):
            return refused('The Users portal did not answer. Run the installer once, then try again.', 503)
        rows = []
        for key, title, detail in ROWS:
            modes = ['isolated', 'none'] if key in OWN else ['shared', 'none'] if key in HOME else list(offered.get(key) or [])
            # Every service can be left off, the Password Manager included.
            if modes and 'none' not in modes:
                modes.append('none')
            if modes:
                rows.append({'key': key, 'name': title, 'detail': detail, 'modes': modes})
        return jsonify({'ok': True, 'services': rows})

    @app.post('/api/invite')
    def invite_person():
        if not admin():
            return refused('Only an Admin can add people.', 403)
        data = request.get_json(silent=True)
        data = data if isinstance(data, dict) else {}
        name = str(data.get('name') or '').strip()
        email = str(data.get('email') or '').strip().lower()
        role = str(data.get('role') or 'user')
        access = data.get('access')
        if not name or len(name) > NAME_LIMIT:
            return refused('Enter a name of 1 to 50 characters.', 400)
        if len(email) > 254 or not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', email):
            return refused('Enter their email address.', 400)
        if role not in ('user', 'admin'):
            return refused('Choose User or Admin.', 400)
        if (not isinstance(access, dict) or set(access) - set(SERVICES) - set(OWN) - set(HOME) - {'passwords'}
                or any(mode not in ('shared', 'isolated', 'none') for mode in access.values())
                or access.get('contacts', 'isolated') == 'shared'
                or any(access.get(key, 'shared') == 'isolated' for key in HOME)):
            return refused('Choose what they get.', 400)
        # Each Smart Home page is on unless the Admin chose No access. Contacts is the person's own, or off.
        home = {**{key: 'off' if access.get(key) == 'none' else 'on' for key in HOME}, 'contacts': 'none' if access.get('contacts') == 'none' else 'isolated'}
        vault = access.get('passwords', 'isolated') != 'none'
        access = {key: mode for key, mode in access.items() if key in SERVICES}
        # Shared logins travel in the new person's vault; with no Password Manager there is nothing to copy them into.
        entries, missing = shared_entries(access, is_admin) if vault else ({}, [])
        secret = secrets.token_bytes(32)
        body = {'name': name, 'email': email, 'role': role,
                'services': {**{key: 'none' for key in SERVICES}, **access, 'passwords': 'isolated' if vault else 'none'},
                'shared_keys': sorted(entries), 'sealed': seal(entries, secret) if entries else '',
                'key': base64.urlsafe_b64encode(secret).decode().rstrip('=') if entries else ''}
        try:
            made = portal(body)
            answer = {key: made[key] for key in ('code', 'join_url', 'qr', 'minutes')}
        except PortalError as error:
            return refused(str(error) or 'The Users portal did not answer.', 400 if str(error) else 503)
        except (KeyError, TypeError):
            return refused('The Users portal did not answer.', 503)
        security.remember_invite(email, home)
        security.remember_invite_phone(answer['code'], email)
        security.audit('invitation_made', status=200)
        response = jsonify({'ok': True, 'missing': missing, **answer})
        response.headers['Cache-Control'] = 'no-store'
        return response

    @app.post('/api/invite/cancel')
    def invite_cancel():
        if not admin():
            return refused('Only an Admin can add people.', 403)
        data = request.get_json(silent=True)
        code = str((data or {}).get('code') or '') if isinstance(data, dict) else ''
        try:
            portal({'cancel': code})
            security.forget_invite_phone(code)
        except PortalError as error:
            return refused(str(error) or 'The Users portal did not answer.', 400 if str(error) else 503)
        security.audit('invitation_cancelled', status=200)
        return jsonify({'ok': True})

    @app.post('/api/invite/status')
    def invite_status():
        if not admin():
            return refused('Only an Admin can add people.', 403)
        data = request.get_json(silent=True)
        code = str((data or {}).get('code') or '') if isinstance(data, dict) else ''
        try:
            found = portal({'status': code})
            titles = {key: title for key, title, _ in ROWS}
            services = [{'name': titles.get(key, key), 'state': state if state in ('waiting', 'created', 'failed') else 'waiting'}
                        for key, state in found['services'].items()]
            answer = {'ok': True, 'state': found['state'] if found['state'] in ('open', 'joined', 'ended') else 'open',
                      'services': services}
        except PortalError as error:
            return refused(str(error) or 'The Users portal did not answer.', 400 if str(error) else 503)
        except (KeyError, TypeError, AttributeError):
            return refused('The Users portal did not answer.', 503)
        response = jsonify(answer)
        response.headers['Cache-Control'] = 'no-store'
        return response
