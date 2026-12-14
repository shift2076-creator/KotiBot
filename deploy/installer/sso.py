"""Set up Paperless sign-in through Pocket ID with no hand-made client and nothing to copy.

Runs on the Pi as part of the installer. It uses Pocket ID's admin API with a key that exists only while this
runs, unless pocket-id.env already holds one. Nothing secret is printed or passed on a command line.
"""
import json
import secrets
import time
from urllib import error as urlerror
from urllib import parse as urlparse
from urllib import request as urlrequest

CLIENT_ID = 'kotibot-paperless'
CALLBACK = '/accounts/oidc/pocket-id/login/callback/'
KEY_NAME = 'STATIC_API_KEY'
DISCOVERY = 'https://id.kotibot.app/.well-known/openid-configuration'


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


def ensure_client(api, callbacks):
    """Create the client, or bring it back to these settings. Everyone with a Pocket ID account may sign in."""
    wanted = {'name': 'Paperless', 'callbackURLs': callbacks, 'logoutCallbackURLs': [], 'isPublic': False,
              'pkceEnabled': True, 'isGroupRestricted': False}
    status, _ = api('GET', '/api/admin/clients/' + CLIENT_ID)
    if status == 404:
        status, _ = api('POST', '/api/admin/clients', dict(wanted, id=CLIENT_ID))
        expected = 201
    elif status == 200:
        status, _ = api('PUT', '/api/admin/clients/' + CLIENT_ID, wanted)
        expected = 200
    else:
        expected = 200
    if status != expected:
        raise SetupError('Pocket ID refused the Paperless client (HTTP ' + str(status) + ').')


def new_secret(api):
    status, reply = api('POST', '/api/admin/clients/' + CLIENT_ID + '/secrets', {})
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


def register(pocket_env, callbacks, *, restart, connect, write, pause=2):
    """Make the client and a secret for it. A key added for this run is removed again, whatever happens."""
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
        ensure_client(api, callbacks)
        return new_secret(api)
    finally:
        if temporary:
            write(pocket_env, before)
            restart('pocket-id')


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
    secret = register(pocket_env, callback_urls(services['paperless']), restart=restart, connect=connect,
                      write=write, pause=pause)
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
