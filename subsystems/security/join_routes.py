"""Joining KotiBot with an invitation, inside KotiBot: the Join page, the vault plan, the Get your apps page.

This replaces the separate Users portal. The people package (subsystems/people) makes the service accounts;
these routes only carry the browser's requests to it and sign the new person in. Off until the installer
writes the people configuration (KOTIBOT_PEOPLE_FOLDER), so a server that has not been updated is unchanged.
"""
import base64
import io
import json
import logging
import os
import secrets
from functools import lru_cache
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import qrcode
import qrcode.image.svg
from flask import abort, jsonify, make_response, redirect, render_template, request, send_file
from itsdangerous import BadSignature, URLSafeTimedSerializer

from server_core import app_sign_ins, usernames
from subsystems.people import invitations
from subsystems.pivault_admin import client_packages as clients
from subsystems.people import join as joining
from subsystems.people.errors import AccountError
from subsystems.people.integrations.native_http import NativeError
from subsystems.people.runtime import PUBLIC_URLS
from subsystems.people.services import ADAPTERS, SIGN_IN

LOGGER = logging.getLogger(__name__)
ROOT = Path(__file__).resolve().parents[2]
STATIC = ROOT / 'static' / 'join'
SCRIPTS = {'account-form.js': 'account-form.js', 'vault.js': 'vault-crypto.js', 'complete.js': 'complete.js',
           'vault-repair.js': 'vault-repair.js'}
PASSKEY_COOKIE = 'kotibot_passkey'
PASSKEY_LIFE = 3600
CREDENTIALS = ('jukebox-accounts', 'paperless-tokens', 'photos-accounts')
# Apps the Get your apps page offers after Key and Bitwarden: key, name, icon, one line.
JOIN_APPS = (('fennec', 'Firefox', 'firefox', 'Web browser'), ('fdroid', 'F-Droid', 'fdroid', 'App store'),
             ('adaway', 'AdAway', 'adaway', 'Ad blocker'), ('jellyfin', 'Jellyfin', 'jellyfin', 'Movies and shows'),
             ('organicmaps', 'Organic Maps', 'organicmaps', 'Offline maps'), ('vibrdrome', 'Vibrdrome', 'vibrdrome', 'Music'))
# The admin's browser reads its own Vaultwarden entries through these three calls only.
PROXY_ROUTES = {'prelogin': ('POST', '/identity/accounts/prelogin'), 'token': ('POST', '/identity/connect/token'),
                'sync': ('GET', '/api/sync?excludeDomains=true')}
TOKEN_FIELDS = {'grant_type', 'username', 'password', 'scope', 'client_id', 'deviceType', 'deviceIdentifier',
                'deviceName'}


def configured():
    return bool(os.environ.get('KOTIBOT_PEOPLE_FOLDER'))


def configure_people():
    """Open the people package from the installer's environment. Returns True when it is set up."""
    folder = os.environ.get('KOTIBOT_PEOPLE_FOLDER')
    if not folder:
        return False
    from subsystems.people import runtime
    origin = (os.environ.get('KOTIBOT_JOIN_ORIGIN') or 'https://192.168.4.90:8449').rstrip('/')
    runtime.configure(os.environ.get('KOTIBOT_PEOPLE_CONFIG') or '', origin)
    invitations.configure(folder)
    joining.configure(invitations.derived_secret('vault-plan'))
    return True


def join_url():
    return (os.environ.get('KOTIBOT_JOIN_ORIGIN') or 'https://192.168.4.90:8449').rstrip('/') + '/join'


def join_apps():
    ready = {row['key'] for row in clients.client_rows() if row['available']}
    return [{'key': key, 'label': label, 'icon': icon, 'about': about,
             'has_icon': (STATIC / 'app-icons' / (icon + '.png')).is_file()}
            for key, label, icon, about in JOIN_APPS if key in ready]


@lru_cache(maxsize=None)
def _text(name):
    return (STATIC / name).read_text(encoding='utf-8')


def register_join_routes(app, security, *, notify=None, now=None):
    if not configured():
        return False
    configure_people()
    if notify is None:
        from subsystems.pivault_admin import notifications

        def notify(reference, title, message, level='error'):
            try:
                notifications.notify('users', reference, title, message, level=level)
            except Exception:
                LOGGER.warning('Could not record an Admin notice')

    passkeys = URLSafeTimedSerializer(invitations.derived_secret('passkey-link'), salt='passkey-link')

    def signed_in():
        email = security.dashboard_session_email()
        user = security.dashboard_users().get(email) if email else None
        return email, user

    def admin():
        return security.dashboard_session_role() == 'admin'

    def page(template, status=200, **context):
        response = make_response(render_template(template, address_domain=usernames.DOMAIN, **context), status)
        response.headers['Cache-Control'] = 'no-store'
        return response

    @app.get('/users/<name>')
    def join_script(name):
        if name == 'kotibot.css':
            return send_file(STATIC / 'kotibot.css', mimetype='text/css')
        if name in SCRIPTS:
            response = make_response(_text(SCRIPTS[name]))
            response.headers['Content-Type'] = 'application/javascript; charset=utf-8'
            return response
        abort(404)

    @app.get('/users/app-icons/<name>.png')
    def join_icon(name):
        path = STATIC / 'app-icons' / (name + '.png')
        if not name.isalpha() or not name.islower() or not path.is_file():
            abort(404)
        response = send_file(path, mimetype='image/png')
        response.headers['Cache-Control'] = 'public, max-age=86400'
        return response

    @app.get('/users/sign-in')
    def join_sign_in():
        return redirect('/')

    @app.route('/join', methods=['GET', 'POST'])
    def join_page():
        if request.method == 'GET':
            return page('join/join.html')
        reference = secrets.token_hex(4)
        username = usernames.clean(request.form.get('username', ''))

        def save(person):
            security.add_joined_user(person.email, person.display_name, person.role, person.service_access,
                                     person.vault_user_id, request.form.get('password', ''), person.vault_items)

        def check(person, password):
            try:
                security.check_new_password(person.email, password)
            except ValueError as error:
                if 'already uses' in str(error):
                    raise AccountError('That username is taken. Choose another.') from None
                raise AccountError(str(error)[:1].upper() + str(error)[1:] + '.') from None

        def tell(title, message, details=None):
            notify(reference, title, message)

        try:
            result = joining.join(request.form.get('code', ''), username, request.form.get('password', ''),
                                  request.form.get('password_confirm', ''), request.form.get('vault_bundle', ''),
                                  ip=security.client_ip(), save=save, notify=tell, check=check)
        except Exception as error:
            if isinstance(error, AccountError) and getattr(error, 'code', None) == 429:
                status, message = 429, ' '.join(error.messages)
            elif isinstance(error, joining.SetupConfigurationError) or getattr(error, 'cleanup_failures', None):
                status, message = 503, ' '.join(error.messages) if isinstance(error, AccountError) else ''
                message = message or 'Account setup is temporarily unavailable. Try again.'
            elif isinstance(error, NativeError):
                status, message = 502, ' '.join(error.messages)
            elif isinstance(error, AccountError):
                status, message = 400, ' '.join(error.messages)
            else:
                LOGGER.exception('Join failed (%s)', reference)
                status, message = 500, 'Account setup failed.'
            security.audit('join_failed', status=status)
            response = page('join/join.html', status, error=message + ' Setup reference: ' + reference + '.', username=username)
            response.headers['X-PiVault-Setup-ID'] = reference
            return response
        for receipt in result.created:
            entry = getattr(receipt, 'sign_in', None)
            if entry and entry[0] in CREDENTIALS and not app_sign_ins.connected(entry[0], result.person.email):
                try:
                    app_sign_ins.store(entry[0], result.person.email, entry[1])
                except (OSError, RuntimeError):
                    LOGGER.warning('A new person\'s app sign-in could not be saved')
        home = security.claim_invite(request.form.get('code', ''))
        if home:
            security.set_dashboard_user_services(result.person.email, home)
        security.audit('person_joined', status=200)
        wants_page = bool(result.person.vault_user_id or result.passkey_link)
        response = redirect('/users/complete' if wants_page else '/')
        security.set_dashboard_cookie(response, result.person.email)
        if result.passkey_link:
            response.set_cookie(PASSKEY_COOKIE, passkeys.dumps(result.passkey_link), max_age=PASSKEY_LIFE,
                                httponly=True, secure=True, samesite='Strict', path='/users')
        return response

    @app.post('/join/plan')
    def join_plan():
        try:
            if not invitations.rate_limit(security.client_ip(), 'vault-plan'):
                return jsonify({'error': 'Too many attempts. Try again later.'}), 429
            answer = joining.plan(request.form.get('code', ''), request.form.get('username', ''))
        except joining.SetupConfigurationError:
            return jsonify({'error': 'Could not prepare account setup.'}), 503
        except AccountError as error:
            return jsonify({'error': ' '.join(error.messages)}), 400
        response = jsonify(answer)
        response.headers['Cache-Control'] = 'no-store'
        return response

    @app.get('/users/complete')
    def join_complete():
        email, user = signed_in()
        if not user:
            return redirect('/')
        try:
            link = passkeys.loads(request.cookies.get(PASSKEY_COOKIE, ''), max_age=PASSKEY_LIFE)
        except BadSignature:
            link = ''
        vault = user.get('vault_user_id') and (user.get('service_access') or {}).get('passwords') == 'isolated'
        if not vault:
            if not link:
                abort(403)
            return page('join/complete.html', passkey_link=link)
        url = PUBLIC_URLS.get('passwords', '')
        if not url:
            return 'The vault client address needs Admin attention.', 503
        output = io.BytesIO()
        qrcode.make(url, image_factory=qrcode.image.svg.SvgPathImage, box_size=5, border=4).save(output)
        return page('join/complete.html', vault_url=url, qr=base64.b64encode(output.getvalue()).decode(),
                    clients=clients.client_rows(), passkey_link=link, apps=join_apps(),
                    saved_count=len(user.get('vault_items') or {}))

    @app.get('/users/clients/<client>')
    def join_download(client):
        email, user = signed_in()
        if not user:
            return redirect('/')
        service = user.get('service_access') or {}
        if user.get('role') != 'admin' and not (user.get('vault_user_id') and service.get('passwords') == 'isolated'):
            abort(403)
        if client not in clients.CLIENTS:
            abort(404)
        release = clients.current_release(client)
        path = clients.release_path(release) if release else None
        if not path or not path.is_file() or path.is_symlink():
            abort(404)
        return send_file(path, as_attachment=client != 'firefox',
                         download_name=clients.download_filename(client, release['version']),
                         mimetype=clients.CLIENTS[client][2])

    @app.route('/users/vault-proxy/<action>', methods=['GET', 'POST'])
    def vault_proxy(action):
        """Admin only. Three Vaultwarden calls relayed so the Admin's browser can read its own shared entries."""
        if not admin():
            abort(403)
        route = PROXY_ROUTES.get(action)
        if not route:
            abort(404)
        method, path = route
        if request.method != method:
            abort(405)
        base = getattr(getattr(ADAPTERS.get('passwords'), 'client', None), 'base_url', '')
        if not base:
            return jsonify({'error': 'The Password Manager is not configured.'}), 503
        headers, body = {'Accept': 'application/json'}, None
        if action == 'prelogin':
            value = request.get_json(silent=True)
            mail = value.get('email') if isinstance(value, dict) and set(value) == {'email'} else None
            if not isinstance(mail, str) or len(mail) > 254 or '@' not in mail:
                return jsonify({'error': 'Invalid request.'}), 400
            body, headers['Content-Type'] = json.dumps({'email': mail}).encode(), 'application/json'
        elif action == 'token':
            if set(request.form) - TOKEN_FIELDS or request.form.get('grant_type') != 'password':
                return jsonify({'error': 'Invalid request.'}), 400
            body = urlencode({key: request.form.get(key, '') for key in TOKEN_FIELDS if key in request.form}).encode()
            headers['Content-Type'] = 'application/x-www-form-urlencoded'
        else:
            authorization = request.headers.get('Authorization', '')
            if not authorization.startswith('Bearer ') or any(c in authorization for c in '\r\n'):
                return jsonify({'error': 'Sign in again.'}), 401
            headers['Authorization'] = authorization
        status = 200
        try:
            with urlopen(Request(base + path, data=body, method=method, headers=headers), timeout=20) as response:
                raw = response.read(4 * 1024 * 1024 + 1)
        except HTTPError as error:
            status, raw = error.code, error.read(64 * 1024)
        except (URLError, OSError):
            return jsonify({'error': 'The Password Manager did not answer.'}), 503
        if len(raw) > 4 * 1024 * 1024:
            return jsonify({'error': 'The Password Manager sent too much data.'}), 502
        try:
            value = json.loads(raw) if raw else {}
        except ValueError:
            return jsonify({'error': 'The Password Manager sent an unreadable reply.'}), 502
        if status >= 400:
            return jsonify({'error': 'The Password Manager rejected the request.', 'status': status}), status
        return jsonify(value)

    @app.post('/api/security/dashboard-users/passkey-link')
    def passkey_link():
        """An Admin's new one-time link for someone who lost their passkey (Pocket ID). Shown once, never kept."""
        if security.dashboard_session_role() != 'admin':
            return jsonify({'ok': False, 'error': 'Only an Admin can do that.'}), 403
        data = request.get_json(silent=True)
        email = usernames.complete(data.get('email') if isinstance(data, dict) else '')
        accounts = SIGN_IN.get('pocket_id')
        if not accounts:
            return jsonify({'ok': False, 'error': 'Passkey sign-in is not set up.'}), 503
        if not email or email not in security.dashboard_users():
            return jsonify({'ok': False, 'error': 'That person has no KotiBot account.'}), 404
        try:
            link = accounts.recovery_link(email)
        except NativeError:
            LOGGER.warning('A passkey link could not be made')
            return jsonify({'ok': False, 'error': 'Pocket ID did not answer.'}), 502
        if not link:
            return jsonify({'ok': False, 'error': 'That person has no passkey sign-in account.'}), 404
        security.audit('passkey_link_made', status=200)
        response = jsonify({'ok': True, 'link': link, 'minutes': 60})
        response.headers['Cache-Control'] = 'no-store'
        return response

    return True
