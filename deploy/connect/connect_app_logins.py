#!/usr/bin/env python3
"""Connect an existing KotiBot account to its apps, using the logins already in Password Manager.

Run on unrelenting after KotiBot is up to date:  python3 deploy/connect/connect_app_logins.py

Your master password is typed only into Bitwarden's own `bw` program. Logins are read into memory, sent only
to KotiBot (and Photos, to make its token) over verified HTTPS, and never printed or written to disk. KotiBot
checks each one against the app before saving it. Running it again only fills what is still missing.
"""
import json
import os
import shutil
import ssl
import subprocess
import sys
import tempfile
import time
from http.cookies import SimpleCookie
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, HTTPSHandler, ProxyHandler, Request, build_opener

KOTIBOT = 'https://kotibot.lan'
PHOTOS = 'https://photos.kotibot.lan/photos'
VAULT = 'https://vault.kotibot.lan'
CA = Path.home() / 'caddy-ca/caddy-root.crt'
LAN = '192.168.4.90'

# app: (addresses a saved login for it may hold, words its name may hold)
APPS = {
    'library': (('library.kotibot.lan', LAN + ':8083', 'kotibot.lan/library'), ('library', 'books', 'calibre')),
    'arcade': (('arcade.kotibot.lan', LAN + ':8000'), ('arcade', 'games', 'retroassembly')),
    'jukebox': (('music.kotibot.lan', LAN + '/music'), ('jukebox', 'music', 'navidrome')),
    'photos': (('photos.kotibot.lan', LAN + ':8446', LAN + ':8447', 'kotibot.lan/photos'), ('photos', 'lychee')),
    'documents': (('paperless.kotibot.lan', 'kotibot.lan:8085', LAN + ':8085'), ('paperless', 'documents')),
}


class Stop(Exception):
    pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def address(uri):
    """(host[:port], first folder) of a saved address; the usual HTTPS port is left out."""
    try:
        parts = urlsplit(uri if '://' in uri else 'https://' + uri)
        host, port = (parts.hostname or '').lower(), parts.port
    except ValueError:
        return '', ''
    if port and port != 443:
        host += f':{port}'
    return host, parts.path.strip('/').split('/')[0].lower()


def logins(items):
    """The personal vault's login entries that have a user name and password."""
    result = []
    for item in items:
        login = item.get('login') or {}
        username, password = login.get('username'), login.get('password')
        if item.get('organizationId') or item.get('deletedDate') or not username or not password \
                or username.startswith('pivault-provisioner'):
            continue
        result.append({'name': item.get('name') or '', 'username': username, 'password': password,
                       'addresses': [address(row.get('uri') or '') for row in login.get('uris') or []]})
    return result


def matches(entries, app):
    """Entries for this app: by saved address, else by name. The same login saved twice is offered once."""
    places, words = APPS[app]
    wanted = [address(place) for place in places]

    def at(entry):
        return any(host == want_host and (not want_folder or folder == want_folder)
                   for host, folder in entry['addresses'] for want_host, want_folder in wanted)

    found = [e for e in entries if at(e)] or [e for e in entries if any(w in e['name'].lower() for w in words)]
    return list({(e['username'], e['password']): e for e in found}.values())


def kotibot_matches(entries):
    others = [entry for app in APPS for entry in matches(entries, app)]
    front = [e for e in entries if any(host in ('kotibot.lan', 'kotibot.app', 'www.kotibot.app', LAN + ':8449')
                                       and folder in ('', 'login') for host, folder in e['addresses'])]
    named = [e for e in entries if 'kotibot' in e['name'].lower() and e not in others]
    found = [e for e in front + named if '@' in e['username']]
    return list({(e['username'], e['password']): e for e in found}.values())


class Web:
    """One signed-in conversation with a server on the home network."""

    def __init__(self, base, context):
        self.base = base
        self.opener = build_opener(ProxyHandler({}), NoRedirect(), HTTPSHandler(context=context))
        self.cookies = {}

    def send(self, path, data=None, headers=None):
        """(status, body, response headers)."""
        headers = {'Origin': '{0.scheme}://{0.netloc}'.format(urlsplit(self.base)), **(headers or {})}
        if self.cookies:
            headers['Cookie'] = '; '.join(f'{name}={value}' for name, value in self.cookies.items())
        try:
            response = self.opener.open(Request(self.base + path, data=data, headers=headers), timeout=30)
        except HTTPError as error:
            response = error
        with response:
            for line in response.headers.get_all('Set-Cookie') or []:
                jar = SimpleCookie()
                jar.load(line)
                self.cookies.update({name: item.coded_value for name, item in jar.items()})
            return response.status, response.read(1024 * 1024), response.headers

    def json(self, path, body=None, headers=None):
        headers = {'Accept': 'application/json', **(headers or {})}
        data = None
        if body is not None:
            data, headers['Content-Type'] = json.dumps(body).encode(), 'application/json'
        status, raw, _ = self.send(path, data, headers)
        try:
            return status, json.loads(raw or b'{}')
        except ValueError:
            return status, {}


def kotibot_sign_in(web, entries):
    for entry in kotibot_matches(entries):
        status, _, headers = web.send('/login', urlencode({'email': entry['username'],
                                                           'password': entry['password']}).encode(),
                                      {'Content-Type': 'application/x-www-form-urlencoded'})
        if status == 303 and 'login_error' not in (headers.get('Location') or ''):
            return entry
        if 'login_error=rate' in (headers.get('Location') or ''):
            raise Stop('KotiBot is holding sign-ins after too many tries. Run this again in a few minutes.')
    raise Stop('No saved login signed in to KotiBot.')


def photos_token(context, username, password):
    """Sign in to Photos the way its page does and make this account's API token."""
    web = Web(PHOTOS, context)
    web.send('/')

    def post(path, body):
        status, reply = web.json(path, body, {'X-XSRF-TOKEN': unquote(web.cookies.get('XSRF-TOKEN', ''))})
        if status >= 300:
            raise ValueError('refused')
        return reply

    post('/api/v2/Auth::login', {'username': username, 'password': password})
    token = post('/api/v2/Profile::resetToken', {}).get('token')
    if not token:
        raise ValueError('no token')
    return token


def pick(question, choices, ask):
    """The chosen entry, or None to skip."""
    print(question)
    for number, entry in enumerate(choices, 1):
        print(f'  {number}. {entry["name"]}  ({entry["username"]})')
    print('  0. Skip')
    while True:
        reply = ask('Number: ').strip()
        if reply.isdigit() and int(reply) <= len(choices):
            return choices[int(reply) - 1] if int(reply) else None


def save(web, app, body, wait):
    """'' when KotiBot accepted it, else its reason."""
    while True:
        status, reply = web.json('/api/app-sign-ins/' + app, body)
        if reply.get('error') != 'too_many_attempts':
            return '' if status == 200 and reply.get('ok') else str(reply.get('error') or status)
        print('  KotiBot asks for a five minute pause; waiting.')
        wait(300)


REASONS = {'sign_in_refused': 'the app refused that login',
           'administrator_login': 'that is an administrator account, which is never shared',
           'app_unreachable': 'KotiBot could not reach the app'}


def connect(web, entries, token_for, ask=input, wait=time.sleep):
    """Fill every missing sign-in. Returns the names still missing."""
    status, listing = web.json('/api/app-sign-ins')
    if status != 200 or 'shared' not in listing:
        raise Stop('KotiBot is not up to date yet. Update it, then run this again.')
    tokens, missing = {}, []
    rows = [(row, False) for row in listing['apps']] + [(row, True) for row in listing['shared']]
    for row, shared in rows:
        app, label = row['key'], row['name'] + (' (shared with everyone)' if shared else '')
        if row['connected'] or app not in APPS:
            print(f'{label}: already connected.')
            continue
        choices = matches(entries, app)
        while True:
            if not choices:
                print(f'{label}: no saved login left to try.')
                missing.append(label)
                break
            if shared:
                entry = pick(f'{label}: everyone you give shared access sees what this account sees. Which login?',
                             choices, ask)
            elif len(choices) == 1:
                entry = choices[0]
            else:
                entry = pick(f'{label}: which login is yours?', choices, ask)
            if entry is None:
                missing.append(label)
                break
            body = {'username': entry['username'], 'secret': entry['password']}
            if app == 'photos':
                try:
                    # One token per Photos account: making a second would cut off the first.
                    token = tokens.get(entry['username']) or token_for(entry['username'], entry['password'])
                except (ValueError, OSError):
                    reason = 'sign_in_refused'
                else:
                    tokens[entry['username']] = token
                    body = {'secret': token}
                    reason = save(web, app, {**body, 'shared': shared}, wait)
            else:
                reason = save(web, app, {**body, 'shared': shared}, wait)
            if not reason:
                print(f'{label}: connected as {entry["username"]}.')
                break
            print(f'{label}: not connected, {REASONS.get(reason, reason)}.')
            choices = [other for other in choices if other is not entry]
    return missing


def vault_items(bw, folder):
    """Every item, after you sign in to Bitwarden's own prompt. Signed out again before returning."""
    env = {**os.environ, 'BITWARDENCLI_APPDATA_DIR': folder}
    env.pop('BW_SESSION', None)
    if CA.is_file():
        env['NODE_EXTRA_CA_CERTS'] = str(CA)

    def run(*arguments, **options):
        done = subprocess.run([bw, *arguments], env=env, stdout=subprocess.PIPE, text=True, **options)
        if done.returncode:
            raise Stop(f'Password Manager step "{arguments[0]}" failed.')
        return done.stdout

    run('config', 'server', VAULT)
    print('\nSign in to Password Manager (email, then master password):')
    env['BW_SESSION'] = run('login', '--raw').strip()
    try:
        return json.loads(run('list', 'items'))
    finally:
        subprocess.run([bw, 'logout'], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def main():
    bw = shutil.which('bw') or shutil.which('bw', path=str(Path.home() / '.local/bin'))
    if not bw:
        raise Stop('Bitwarden\'s "bw" program was not found. Run this on unrelenting.')
    context = ssl.create_default_context()
    if CA.is_file():
        context.load_verify_locations(CA)
    with tempfile.TemporaryDirectory() as folder:
        entries = logins(vault_items(bw, folder))
    web = Web(KOTIBOT, context)
    print('Signed in to KotiBot as ' + kotibot_sign_in(web, entries)['username'] + '.\n')
    try:
        missing = connect(web, entries, lambda user, password: photos_token(context, user, password))
    finally:
        web.json('/api/security/dashboard-logout', {})
    print('\nAll connected.' if not missing else '\nStill to connect (KotiBot, Settings, App Sign-ins): '
          + ', '.join(missing))


if __name__ == '__main__':
    try:
        main()
    except (Stop, URLError, OSError, ValueError) as problem:
        sys.exit('STOPPED: ' + str(problem))
    except KeyboardInterrupt:
        sys.exit('\nStopped.')
