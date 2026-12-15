"""Set up app sign-in through Pocket ID with no hand-made client and nothing to copy.

Runs on the Pi as part of the installer. It uses Pocket ID's admin API with a key that exists only while this
runs, unless pocket-id.env already holds one. Nothing secret is printed or passed on a command line.
"""
import json
from pathlib import Path
import secrets
import time
from urllib import error as urlerror
from urllib import parse as urlparse
from urllib import request as urlrequest

CLIENT_ID = 'kotibot-paperless'
CALLBACK = '/accounts/oidc/pocket-id/login/callback/'
KEY_NAME = 'STATIC_API_KEY'
ISSUER = 'https://id.kotibot.app'
DISCOVERY = ISSUER + '/.well-known/openid-configuration'
HOST = 'id.kotibot.app:192.168.4.90'
# The name the dashboard links to; the sign-in must start and end on the same one.
LYCHEE_CALLBACK = 'https://photos.kotibot.lan/photos/auth/pocketid/redirect'
GATE_CALLBACKS = ('https://music.kotibot.lan/auth/gate/music/callback',
                  'https://library.kotibot.lan/auth/gate/library/callback')


class SetupError(Exception):
    pass


class PocketId:
    """The few admin calls needed, sent straight to the container."""

    def __init__(self, base, key):
        self.base, self.key = base, key

    def __call__(self, method, path, body=None):
        headers = {'X-API-Key': self.key, 'Accept': 'application/json'}
        data = None
        if body is not None:
            data, headers['Content-Type'] = json.dumps(body).encode(), 'application/json'
        request = urlrequest.Request(self.base + path, data=data, headers=headers, method=method)
        opener = urlrequest.build_opener(urlrequest.ProxyHandler({}))
        try:
            with opener.open(request, timeout=15) as response:
                payload = response.read()
                return response.status, json.loads(payload) if payload else {}
        except urlerror.HTTPError as error:
            return error.code, {}
        except (OSError, ValueError) as error:
            raise SetupError('Pocket ID did not answer (' + type(error).__name__ + ').') from None


def callback_urls(service):
    """Every address Paperless already accepts sign-ins on, as callback URLs."""
    environment = service.get('environment') or {}
    if isinstance(environment, list):
        environment = dict(item.split('=', 1) for item in environment if '=' in item)
    listed = str(environment.get('PAPERLESS_URL', '')) + ',' + str(environment.get('PAPERLESS_CSRF_TRUSTED_ORIGINS', ''))
    urls = []
    for origin in listed.split(','):
        origin = origin.strip().rstrip('/')
        if urlparse.urlsplit(origin).scheme == 'https' and origin + CALLBACK not in urls:
            urls.append(origin + CALLBACK)
    if not urls:
        raise SetupError('Paperless has no HTTPS address in the compose file.')
    return urls


def ensure_client(api, callbacks, client_id=CLIENT_ID, name='Paperless'):
    """Create the client, or bring it back to these settings. Everyone with a Pocket ID account may sign in."""
    wanted = {'name': name, 'callbackURLs': callbacks, 'logoutCallbackURLs': [], 'isPublic': False,
              'pkceEnabled': True, 'isGroupRestricted': False}
    status, _ = api('GET', '/api/admin/clients/' + client_id)
    if status == 404:
        status, _ = api('POST', '/api/admin/clients', dict(wanted, id=client_id))
        expected = 201
    elif status == 200:
        status, _ = api('PUT', '/api/admin/clients/' + client_id, wanted)
        expected = 200
    else:
        expected = 200
    if status != expected:
        raise SetupError('Pocket ID refused the ' + name + ' client (HTTP ' + str(status) + ').')


def new_secret(api, client_id=CLIENT_ID):
    status, reply = api('POST', '/api/admin/clients/' + client_id + '/secrets', {})
    if status != 201 or not reply.get('secret'):
        raise SetupError('Pocket ID did not make a client secret (HTTP ' + str(status) + ').')
    return reply['secret']


def stored_key(text):
    for line in text.splitlines():
        if line.startswith(KEY_NAME + '='):
            return line.split('=', 1)[1].strip()
    return ''


def wait_for(api, attempts=60, pause=2):
    for attempt in range(attempts):
        try:
            if api('GET', '/healthz')[0] in (200, 204):
                return
        except SetupError:
            pass
        if attempt + 1 < attempts:
            time.sleep(pause)
    raise SetupError('Pocket ID did not come back after its restart.')


def mark_emails_verified(api):
    """Vaultwarden links an existing vault to a Pocket ID account only when the email is marked verified.

    An administrator made every account, so the address is vouched for. Pocket ID clears the mark again if the
    person changes the address themselves.
    """
    page, total = 1, 1
    while page <= total:
        status, reply = api('GET', '/api/admin/users?pagination%5Blimit%5D=100&pagination%5Bpage%5D=' + str(page))
        if status != 200:
            raise SetupError('Pocket ID did not list its users (HTTP ' + str(status) + ').')
        for user in reply.get('data') or []:
            if user.get('email') and not user.get('emailVerified'):
                status, _ = api('PATCH', '/api/admin/users/' + urlparse.quote(str(user['id']), safe=''),
                                {'emailVerified': True})
                if status != 200:
                    raise SetupError('Pocket ID did not mark an email verified (HTTP ' + str(status) + ').')
        total = (reply.get('pagination') or {}).get('totalPages', 1)
        page += 1


def register(pocket_env, wanted, *, restart, connect, write, verify_emails=False, pause=2):
    """Make the clients and a secret for each. A key added for this run is removed again, whatever happens.

    `wanted` is a list of (client ID, name, callback URLs). Returns {client ID: secret}.
    """
    before = pocket_env.read_text()
    key = stored_key(before)
    temporary = not key
    try:
        if temporary:
            key = secrets.token_urlsafe(32)
            write(pocket_env, before.rstrip('\n') + '\n' + KEY_NAME + '=' + key + '\n')
            restart('pocket-id')
        api = connect(key)
        wait_for(api, pause=pause)
        made = {}
        for client_id, name, callbacks in wanted:
            ensure_client(api, callbacks, client_id, name)
            made[client_id] = new_secret(api, client_id)
        if verify_emails:
            mark_emails_verified(api)
        return made
    finally:
        if temporary:
            write(pocket_env, before)
            restart('pocket-id')


def keep_admin_key(compose, pocket_env, native, *, parse, restart, check, write, say):
    """Give KotiBot a lasting Pocket ID key, so a person who joins gets their account made for them.

    The key can manage every Pocket ID account. It stays in two private server files.
    """
    if 'pocket-id' not in parse(compose.read_text()).get('services', {}) or not pocket_env.is_file() \
            or not native.is_file():
        return
    before = pocket_env.read_text()
    key = stored_key(before)
    if not key:
        key = secrets.token_urlsafe(32)
        write(pocket_env, before.rstrip('\n') + '\n' + KEY_NAME + '=' + key + '\n')
        restart('pocket-id')
    config = json.loads(native.read_text())
    # KotiBot runs on the host network, so it cannot use the container name; it reaches Pocket ID by its own address.
    wanted = {'origin': ISSUER, 'api_key': key}
    if config.get('pocket_id') != wanted:
        config['pocket_id'] = wanted
        write(native, json.dumps(config, indent=2) + '\n')
        restart('kotibot')
    check(wanted['origin'])
    say('Single sign-on: people who join now get their Pocket ID account made for them.')


def add_to_service(text, service, env_path=None):
    """Give one compose service the address of Pocket ID, and its sign-in env file when it takes one.

    Other lines stay as they are.
    """
    lines = text.split('\n')
    header = '  ' + service + ':'
    if header not in lines:
        raise SetupError('No ' + service + ' service found in the compose file.')
    start = lines.index(header) + 1
    end = start
    while end < len(lines) and (not lines[end].strip() or lines[end].startswith('   ')):
        end += 1
    block = lines[start:end]
    tail = []
    while block and not block[-1].strip():
        tail.insert(0, block.pop())
    item = ['    - path: ' + str(env_path), '      required: false']
    if env_path and item[0] not in block:
        if '    env_file:' not in block:
            if any(line.startswith('    env_file:') for line in block):
                raise SetupError('The env_file of ' + service + ' is not a list.')
            block.append('    env_file:')
        at = block.index('    env_file:') + 1
        while at < len(block) and block[at].startswith(('    - ', '      ')):
            at += 1
        block[at:at] = item
    if '    - ' + HOST not in block:
        if '    extra_hosts:' in block:
            block.insert(block.index('    extra_hosts:') + 1, '    - ' + HOST)
        else:
            block += ['    extra_hosts:', '    - ' + HOST]
    lines[start:end] = block + tail
    return '\n'.join(lines)


def env_lines(values):
    for value in values.values():
        if not value or any(c.isspace() or c in '\'"\\$#' for c in value):
            raise SetupError('A sign-in value is empty or holds characters an env file would change.')
    return ''.join(name + '=' + value + '\n' for name, value in values.items())


def vaultwarden_env(secret):
    """Only existing vaults can sign in this way; the master password still opens the vault."""
    return env_lines({'SSO_ENABLED': 'true', 'SSO_ONLY': 'false', 'SSO_AUTHORITY': ISSUER,
                      'SSO_CLIENT_ID': 'kotibot-vaultwarden', 'SSO_CLIENT_SECRET': secret, 'SSO_PKCE': 'true',
                      'SSO_SIGNUPS_ALLOWED': 'false', 'SSO_SIGNUPS_MATCH_EMAIL': 'true',
                      'SSO_AUTH_ONLY_NOT_SESSION': 'true'})


def lychee_env(secret):
    return env_lines({'POCKETID_CLIENT_ID': 'kotibot-lychee', 'POCKETID_CLIENT_SECRET': secret,
                      'POCKETID_BASE_URL': ISSUER, 'POCKETID_REDIRECT_URI': LYCHEE_CALLBACK})


def kotibot_client(secret):
    """One line: KotiBot refuses a text credential that spans several."""
    return json.dumps({'issuer': ISSUER, 'client_id': 'kotibot-home', 'client_secret': secret}) + '\n'


def kotibot_callbacks(service):
    """One callback for every address the dashboard already accepts."""
    environment = service.get('environment') or {}
    if isinstance(environment, list):
        environment = dict(item.split('=', 1) for item in environment if '=' in item)
    urls = [origin.strip().rstrip('/') + '/auth/pocket-id/callback'
            for origin in str(environment.get('KOTIBOT_ALLOWED_ORIGINS', '')).split(',')
            if urlparse.urlsplit(origin.strip()).scheme == 'https']
    if not urls:
        raise SetupError('KotiBot has no HTTPS address in the compose file.')
    # The gate in front of Music and Library signs in on their names (gate.py).
    return urls + list(GATE_CALLBACKS)


APPS = (
    {'service': 'vaultwarden', 'name': 'Vaultwarden', 'client_id': 'kotibot-vaultwarden',
     'callbacks': ['https://vault.kotibot.lan/identity/connect/oidc-signin'],
     'env_path': '/srv/pi-server/config/users/vaultwarden-sso.env', 'env_text': vaultwarden_env,
     'verified_email': True,
     # Settings saved from Vaultwarden's admin page replace the env file, so its sign-in keys are taken out.
     'saved_settings': '/srv/pi-server/config/vaultwarden/config.json'},
    {'service': 'lychee', 'name': 'Lychee', 'client_id': 'kotibot-lychee', 'callbacks': [LYCHEE_CALLBACK],
     'env_path': '/srv/pi-server/config/lychee/sso.env', 'env_text': lychee_env, 'verified_email': False},
    # KotiBot reads a credential file, not an env file. It is mounted read-only and owned by KotiBot's user.
    {'service': 'kotibot', 'name': 'KotiBot', 'client_id': 'kotibot-home', 'callbacks': kotibot_callbacks,
     'env_path': '/srv/disk1/kotibot/credentials/pocket-id-client', 'env_text': kotibot_client,
     'verified_email': True, 'env_file': False, 'owner': 1000},
)


def without_sso_keys(text):
    """Vaultwarden's saved settings without the sign-in ones, or None when it holds none."""
    settings = json.loads(text)
    kept = {key: value for key, value in settings.items() if not key.startswith('sso_')}
    return None if len(kept) == len(settings) else json.dumps(kept, indent=2) + '\n'


def compose_text(text, app):
    return add_to_service(text, app['service'], app['env_path'] if app.get('env_file', True) else None)


def setup_apps(compose, pocket_env, apps, *, parse, restart, connect, check, write, say, own=None, pause=2):
    """Set up each app that is installed and not yet set up. One app failing leaves the others in place.

    `check(service)` proves the running app can reach Pocket ID. Returns the names of apps that failed.
    """
    services = parse(compose.read_text()).get('services', {})
    if 'pocket-id' not in services or not pocket_env.is_file():
        say('Single sign-on: skipped, this system does not run Pocket ID.')
        return []
    pending = []
    for app in apps:
        if app['service'] not in services:
            continue
        env = Path(app['env_path'])
        text = compose.read_text()
        if (env.is_file() and app['client_id'] in env.read_text()
                and compose_text(text, app) == text):
            say('Single sign-on: ' + app['name'] + ' is already set up.')
            continue
        pending.append(app)
    if not pending:
        return []
    say('Single sign-on: registering ' + ', '.join(app['name'] for app in pending) + ' with Pocket ID…')
    wanted = [(app['client_id'], app['name'],
               app['callbacks'](services[app['service']]) if callable(app['callbacks']) else app['callbacks'])
              for app in pending]
    made = register(pocket_env, wanted,
                    restart=restart, connect=connect, write=write, pause=pause,
                    verify_emails=any(app['verified_email'] for app in pending))
    failed = []
    for app in pending:
        env = Path(app['env_path'])
        original = compose.read_text()
        previous = env.read_text() if env.is_file() else None
        saved = Path(app['saved_settings']) if app.get('saved_settings') else None
        saved_before = saved.read_text() if saved and saved.is_file() else None
        try:
            if saved_before is not None:
                cleaned = without_sso_keys(saved_before)
                if cleaned is not None:
                    write(saved, cleaned)
            write(env, app['env_text'](made[app['client_id']]))
            if own and app.get('owner') is not None:
                own(env, app['owner'])
            changed = compose_text(original, app)
            if changed != original:
                write(compose, changed)
            restart(app['service'])
            check(app['service'])
        except (Exception, SystemExit) as error:
            write(compose, original)
            if saved_before is not None:
                write(saved, saved_before)
            if previous is None:
                env.unlink(missing_ok=True)
            else:
                write(env, previous)
            restart(app['service'])
            failed.append(app['name'])
            say('ERROR: ' + app['name'] + ' sign-in FAILED and was put back as it was. ' + str(error))
            continue
        say('Single sign-on: ' + app['name'] + ' is ready.')
    return failed


def setup_paperless(compose, sso_env, pocket_env, paperless, *, parse, restart, connect, check, write, say, pause=2):
    """`paperless` is the add_paperless_sso module. Returns True when something was set up."""
    original = compose.read_text()
    services = parse(original).get('services', {})
    if 'pocket-id' not in services or 'paperless' not in services or not pocket_env.is_file():
        say('Single sign-on: skipped, this system does not run both Pocket ID and Paperless.')
        return False
    changed = paperless.add_to_service(original)
    previous = sso_env.read_text() if sso_env.is_file() else None
    if changed == original and previous and '"client_id":"' + CLIENT_ID + '"' in previous:
        say('Single sign-on: Paperless is already set up.')
        return False
    say('Single sign-on: registering Paperless with Pocket ID…')
    secret = register(pocket_env, [(CLIENT_ID, 'Paperless', callback_urls(services['paperless']))],
                      restart=restart, connect=connect, write=write, pause=pause)[CLIENT_ID]
    try:
        write(sso_env, paperless.env_text(CLIENT_ID, secret))
        if changed != original:
            write(compose, changed)
        restart('paperless')
        check()
    except BaseException:
        write(compose, original)
        if previous is None:
            sso_env.unlink(missing_ok=True)
        else:
            write(sso_env, previous)
        restart('paperless')
        raise
    say('Single sign-on: Paperless is ready.')
    return True
