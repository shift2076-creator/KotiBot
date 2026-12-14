"""Pocket ID sign-in for Navidrome and Calibre-Web, which cannot do it themselves.

Caddy asks `/auth/gate/<app>/check` about each web request on the app's own name (deploy/installer/gate.py).
For a signed-in person the answer names their user in that app, and Caddy passes it on under a header name
only it and the app know. Anyone else is passed through unnamed, so the app's own password sign-in and the
phone apps work as before.

A person is only ever signed in as the user they connected under Settings, App Sign-ins (the app accepted
their password for it then).
"""
import html
import secrets
from threading import Lock
import time
from urllib import parse as urlparse

from flask import Response, redirect, request

from server_core import app_sign_ins
from server_core.credentials import CredentialMissingError
from subsystems.media.calibre_shelf import parse_accounts
from subsystems.security.pocket_id_login import Refused
from subsystems.security.portal_accounts import saved_access

USER_HEADER = 'X-Gate-User'
SESSION_COOKIE = '__Host-kotibot_gate'
PASSWORD_COOKIE = '__Host-kotibot_gate_password'
STATE_COOKIE = 'kotibot_gate_state'
SESSION_SECONDS = 12 * 60 * 60
PASSWORD_SECONDS = 60 * 60
SESSION_LIMIT = 200

# entry: opening one of these pages in a browser starts the sign-in.
APPS = {
    'music': {'name': 'Music', 'host': 'music.kotibot.lan', 'credential': 'jukebox-accounts',
              'shared_sign_in': True, 'service': 'music', 'home': '/music/', 'entry': ('/music', '/music/', '/music/app', '/music/app/')},
    'library': {'name': 'Library', 'host': 'library.kotibot.lan', 'credential': 'calibre-accounts',
                # A shared Library login can be an administrator, so it never signs a browser in.
                'shared_sign_in': False, 'service': 'books', 'home': '/', 'entry': ('/', '/login')},
}


class AppGate:
    def __init__(self, security, login, *, read=app_sign_ins.read, clock=time.time):
        self.security, self.login, self.read, self.clock = security, login, read, clock
        self.sessions = {}
        self.lock = Lock()

    def app(self, key):
        """The app, only when asked on its own name."""
        app = APPS.get(key)
        return app if app and str(request.host or '').lower() == app['host'] else None

    def app_user(self, app, email):
        """This person's user name in the app, or ''."""
        record = self.security.dashboard_users().get(email)
        if record is None or saved_access(record.get('service_access')).get(app['service']) == 'none':
            return ''
        try:
            entry = parse_accounts(self.read(app['credential'], with_shared=app['shared_sign_in'])).get(email)
        except (CredentialMissingError, RuntimeError, OSError):
            return ''
        name = entry[0] if entry else ''
        return name if name.isascii() and name.isprintable() else ''

    def session_email(self):
        token = str(request.cookies.get(SESSION_COOKIE) or '')
        with self.lock:
            item = self.sessions.get(token)
        if not item or item['expires'] <= self.clock():
            return ''
        record = self.security.dashboard_users().get(item['email'])
        if record is None or record.get('session_version') != item['version']:
            return ''
        return item['email']

    def check(self, key):
        app = self.app(key)
        if not app:
            return Response(status=404)
        response = Response(status=204)
        email = self.session_email()
        if email:
            name = self.app_user(app, email)
            if name:
                response.headers[USER_HEADER] = name
            return response
        path = urlparse.urlsplit(str(request.headers.get('X-Forwarded-Uri') or '')).path
        if (request.headers.get('X-Forwarded-Method', 'GET') == 'GET'
                and request.headers.get('Sec-Fetch-Dest') == 'document' and path in app['entry']
                and not request.cookies.get(PASSWORD_COOKIE) and self.login.client()):
            return redirect(f'/auth/gate/{key}/start', code=303)
        return response

    def start(self, key):
        app = self.app(key)
        if not app:
            return Response(status=404)
        try:
            return self.login.authorize_redirect('https://' + app['host'], f'/auth/gate/{key}/callback',
                                                 STATE_COOKIE, '/auth/gate')
        except Refused as refused:
            return self.failed(key, app, refused.reason)

    def callback(self, key):
        app = self.app(key)
        if not app:
            return Response(status=404)
        try:
            email = self.login.returned_email(f'/auth/gate/{key}/callback', STATE_COOKIE)
        except Refused as refused:
            return self.failed(key, app, refused.reason)
        if not self.app_user(app, email):
            return self.failed(key, app, 'not_connected')
        record = self.security.dashboard_users()[email]
        token, now = secrets.token_urlsafe(32), self.clock()
        with self.lock:
            for old in [old for old, item in self.sessions.items() if item['expires'] <= now]:
                del self.sessions[old]
            while len(self.sessions) >= SESSION_LIMIT:
                del self.sessions[next(iter(self.sessions))]
            self.sessions[token] = {'email': email, 'version': record.get('session_version'),
                                    'expires': now + SESSION_SECONDS}
        response = redirect(app['home'], code=303)
        response.headers['Cache-Control'] = 'no-store'
        response.delete_cookie(STATE_COOKIE, path='/auth/gate')
        response.set_cookie(SESSION_COOKIE, token, max_age=SESSION_SECONDS, httponly=True, secure=True,
                            samesite='Lax', path='/')
        self.security.audit('app_gate_signed_in', status=200, email=email, app=key)
        return response

    def use_password(self, app, response):
        """Stop sending this browser to Pocket ID for a while."""
        response.set_cookie(PASSWORD_COOKIE, '1', max_age=PASSWORD_SECONDS, httponly=True, secure=True,
                            samesite='Lax', path='/')
        return response

    def password(self, key):
        app = self.app(key)
        return self.use_password(app, redirect(app['home'], code=303)) if app else Response(status=404)

    def failed(self, key, app, reason):
        self.security.audit('app_gate_failed', status=401, app=key, reason=reason)
        why = ('Connect your sign-in first: in KotiBot, open Settings, App Sign-ins.'
               if reason == 'not_connected' else 'Pocket ID sign-in did not work.')
        page = ('<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
                f'<title>{html.escape(app["name"])}</title><p>{why}</p>'
                f'<p><a href="{html.escape(app["home"])}">Use the app\'s password instead</a></p>')
        response = Response(page, status=401, mimetype='text/html')
        response.headers['Cache-Control'] = 'no-store'
        response.delete_cookie(STATE_COOKIE, path='/auth/gate')
        return self.use_password(app, response)


def register_app_gate(app, security, login, **options):
    gate = AppGate(security, login, **options)
    for action in ('check', 'start', 'callback', 'password'):
        app.add_url_rule(f'/auth/gate/<key>/{action}', f'app_gate_{action}', getattr(gate, action),
                         methods=['GET'])
    return gate
