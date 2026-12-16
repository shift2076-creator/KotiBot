#!/usr/bin/env python3
"""Create the shared `family` accounts and save each as the shared User sign-in in KotiBot.

Run on the Pi, from the repository checkout that a deploy leaves in /tmp/kb-build:

    sudo python3 deploy/stack/kotibot/set_family_accounts.py

For each app it asks for the `family` password (hidden; empty skips the app):

  Library, Arcade  the account already exists; the sign-in is checked and saved.
  Jukebox, Photos  the account is created with the administrator login KotiBot already holds
                   (users/native.json), then checked and saved. An account that already exists
                   is never reset or overwritten; its password is only checked.

Saved sign-ins go into KotiBot's own sign-in file (what Settings, Services writes), so the Services
page shows them as connected. Nothing secret is printed or taken from the command line.
"""
import base64
import getpass
import json
import os
import sys
import tempfile
from pathlib import Path
from urllib import error as urlerror
from urllib import parse as urlparse
from urllib import request as urlrequest

NATIVE = '/srv/pi-server/config/users/native.json'
SIGN_INS = '/srv/disk1/kotibot/data/protected/app_sign_ins/accounts.json'
OWNER = 1000
TIMEOUT = 15

USER = 'family'
NAME = 'Jung Family'
EMAIL = 'matthewjung@protonmail.com'

LIBRARY = 'http://172.18.0.1:8083'
ARCADE = 'http://172.18.0.1:8001'
JUKEBOX = 'http://172.18.0.1:4533/music'
PHOTOS = 'http://172.18.0.1:8002'

# The key KotiBot keeps the shared logins under, and its name for each app's credential.
SHARED = 'shared'
CREDENTIALS = {'Library': 'calibre-accounts', 'Arcade': 'arcade-accounts',
               'Jukebox': 'jukebox-accounts', 'Photos': 'photos-accounts'}


class _NoRedirect(urlrequest.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def call(method, url, body=None, headers=None, form=False):
    """(status, decoded JSON or None). No proxy, no redirects; secrets stay in headers and bodies."""
    headers = dict(headers or {})
    data = None
    # As KotiBot's own client does, JSON goes out with both headers, even on a read (Lychee answers 406 without them).
    headers.setdefault('Content-Type', 'application/x-www-form-urlencoded' if form else 'application/json')
    headers.setdefault('Accept', 'application/json')
    if body is not None:
        data = urlparse.urlencode(body).encode() if form else json.dumps(body).encode()
    opener = urlrequest.build_opener(urlrequest.ProxyHandler({}), _NoRedirect)
    try:
        with opener.open(urlrequest.Request(url, data=data, headers=headers, method=method), timeout=TIMEOUT) as reply:
            status, raw = reply.status, reply.read(256 * 1024)
    except urlerror.HTTPError as problem:
        # A read sent nothing secret, and a 422 only names the rule that failed, so the app's own short message is safe to show;
        # any other write's reply is dropped.
        status, raw = problem.code, (problem.read(4096) if method == 'GET' or problem.code == 422 else b'')
    try:
        return status, json.loads(raw or b'null')
    except ValueError:
        return status, None


def reason(value):
    """The app's own `message` from an error reply, cut short, or ''."""
    message = value.get('message') if isinstance(value, dict) else None
    return ': ' + ' '.join(message.split())[:160] if isinstance(message, str) else ''


def rows(value):
    value = value.get('data', value) if isinstance(value, dict) else value
    return value if isinstance(value, list) else []


def check_library(password, send=call, base=LIBRARY):
    token = base64.b64encode(f'{USER}:{password}'.encode()).decode()
    status, _ = send('GET', base + '/opds/shelfindex', headers={'Authorization': 'Basic ' + token})
    return {'username': USER, 'password': password} if status == 200 else None


def check_arcade(password, send=call, base=ARCADE):
    status, _ = send('POST', base + '/api/v1/auth/login', {'username': USER, 'password': password}, form=True)
    return {'username': USER, 'password': password} if status == 200 else None


def jukebox(password, native, send=call, base=JUKEBOX):
    """Create the Navidrome account when it is missing, then check the sign-in. The entry, or None."""
    music = native.get('navidrome') or {}
    status, login = send('POST', base + '/auth/login',
                         {'username': music.get('admin_username'), 'password': music.get('admin_password')})
    if status != 200 or not isinstance(login, dict) or login.get('isAdmin') is not True or not login.get('token'):
        raise RuntimeError('Navidrome did not accept the administrator login from native.json')
    admin = {'X-ND-Authorization': 'Bearer ' + login['token']}
    _, users = send('GET', base + '/api/user', headers=admin)
    if not any(str(row.get('userName', '')).casefold() == USER for row in rows(users) if isinstance(row, dict)):
        _, libraries = send('GET', base + '/api/library', headers=admin)
        available = {row['id'] for row in rows(libraries) if isinstance(row, dict) and isinstance(row.get('id'), int)}
        wanted = set(music.get('library_ids') or available)
        if not wanted or not wanted <= available:
            raise RuntimeError('Navidrome has no usable shared library')
        status, made = send('POST', base + '/api/user', {
            'userName': USER, 'name': NAME, 'email': EMAIL, 'password': password, 'isAdmin': False}, headers=admin)
        if status not in (200, 201) or not isinstance(made, dict) or not made.get('id'):
            raise RuntimeError(f'Navidrome would not create the account (HTTP {status})')
        status, _ = send('PUT', base + '/api/user/' + urlparse.quote(made['id'], safe='') + '/library',
                         {'libraryIds': sorted(wanted)}, headers=admin)
        if status != 200:
            raise RuntimeError(f'Navidrome would not give the account its libraries (HTTP {status})')
    status, own = send('POST', base + '/auth/login', {'username': USER, 'password': password})
    if status != 200 or not isinstance(own, dict) or own.get('isAdmin'):
        return None
    return {'username': USER, 'password': password}


def photos(password, native, send=call, token_for=None, base=PHOTOS):
    """Create the Lychee account when it is missing, then take its API token. The entry, or None."""
    admin = {'Authorization': 'Bearer ' + str((native.get('lychee') or {}).get('admin_token') or ''),
             'Accept': 'application/json'}
    status, users = send('GET', base + '/api/v2/UserManagement', headers=admin)
    if status != 200:
        raise RuntimeError(f'Lychee did not accept the administrator token from native.json (HTTP {status}{reason(users)})')
    if not any(str(row.get('username', '')).casefold() == USER for row in rows(users) if isinstance(row, dict)):
        status, made = send('POST', base + '/api/v2/UserManagement', {
            'username': USER, 'password': password, 'may_upload': True, 'may_edit_own_settings': True}, headers=admin)
        if status not in (200, 201) or not isinstance(made, dict) or not isinstance(made.get('id'), int):
            raise RuntimeError(f'Lychee would not create the account (HTTP {status})')
    if token_for is None:
        sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
        from subsystems.people.integrations.lychee import api_token as token_for
    try:
        token = token_for(base, USER, password)
    except (OSError, ValueError, KeyError, TypeError):
        return None
    status, own = send('GET', base + '/api/v2/Auth::user', headers={
        'Authorization': 'Bearer ' + token, 'Accept': 'application/json'})
    return {'token': token} if status == 200 and isinstance(own, dict) and own.get('username') == USER else None


def merge_shared(text, entries):
    """The new sign-in file text: the shared logins in `entries` (credential -> entry) laid over what is there."""
    data = json.loads(text) if text.strip() else {}
    if not isinstance(data, dict):
        raise ValueError('not a JSON object')
    data[SHARED] = {**(data.get(SHARED) or {}), **entries}
    return json.dumps(data)


def write(path, text, owner=OWNER):
    handle, temporary = tempfile.mkstemp(dir=os.path.dirname(path), prefix='.sign-ins-')
    try:
        with os.fdopen(handle, 'w', encoding='utf-8') as stream:
            stream.write(text)
        os.chmod(temporary, 0o600)
        if owner is not None:
            os.chown(temporary, owner, owner)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def main():
    if not os.path.isdir(os.path.dirname(SIGN_INS)):
        sys.exit(f'{os.path.dirname(SIGN_INS)} is missing. Open Settings, Services once, then run this again.')
    with open(NATIVE, encoding='utf-8') as stream:
        native = json.load(stream)
    steps = [('Library', lambda p: check_library(p)), ('Arcade', lambda p: check_arcade(p)),
             ('Jukebox', lambda p: jukebox(p, native)), ('Photos', lambda p: photos(p, native))]
    saved, report = {}, []
    for app, run in steps:
        password = getpass.getpass(f'{app}: password for {USER} (empty skips): ')
        if not password:
            report.append(f'{app}: skipped')
            continue
        try:
            entry = run(password)
        except (RuntimeError, urlerror.URLError, OSError) as problem:
            report.append(f'{app}: stopped, nothing saved ({problem})')
            continue
        if entry is None:
            report.append(f'{app}: the app refused that sign-in, nothing saved')
            continue
        saved[CREDENTIALS[app]] = entry
        report.append(f'{app}: connected')
    if saved:
        try:
            with open(SIGN_INS, encoding='utf-8') as stream:
                old = stream.read()
        except FileNotFoundError:
            old = ''
        write(SIGN_INS, merge_shared(old, saved))
    print('\n'.join(report))
    if saved:
        print('Saved. Reload Settings, Services to see the User sign-ins.')


if __name__ == '__main__':
    main()
