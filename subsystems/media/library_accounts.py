"""Give each person whose Library access is their own a Calibre-Web account, with nothing for them to do.

KotiBot makes it with an Admin's own Library sign-in (Settings, Services), never as an administrator,
and keeps the password to itself: the Home card and the Library gate use it. An account that already
exists in Calibre-Web is never taken over.
"""
import base64
import html
from http import cookiejar
import json
import logging
import os
import re
import secrets
from threading import Lock, Thread
from urllib import parse as urlparse
from urllib import request as urlrequest

from server_core import app_sign_ins
from subsystems.media.calibre_shelf import parse_accounts
from subsystems.security.portal_accounts import saved_access

LOGGER = logging.getLogger(__name__)
CREDENTIAL = 'calibre-accounts'
TIMEOUT = 15
# Read, download and keep their own shelves. No admin, upload, edit, delete or password change.
ROLES = ('download_role', 'viewer_role')
_lock = Lock()


class Refused(Exception):
    """Calibre-Web did not accept the sign-in as an administrator, or did not make the account."""


def _browser():
    return urlrequest.build_opener(urlrequest.ProxyHandler({}), urlrequest.HTTPCookieProcessor(cookiejar.CookieJar()))


def _call(browser, url, fields=None):
    data = urlparse.urlencode(fields).encode() if fields is not None else None
    with browser.open(urlrequest.Request(url, data=data), timeout=TIMEOUT) as response:
        return response.geturl(), response.read(1024 * 1024).decode('utf-8', 'replace')


def _token(page):
    found = re.search(r'name="csrf_token" value="([^"]+)"', page)
    if not found:
        raise Refused('no form')
    return html.unescape(found.group(1))


def new_password():
    # Calibre-Web asks for a lower case letter, a capital, a digit and a symbol.
    return secrets.token_urlsafe(24) + 'aA1!'


def _admin_form(browser, base, name, password):
    """Sign in and open Calibre-Web's new-user form, which only an administrator can."""
    _, page = _call(browser, base + '/login')
    try:
        where, _ = _call(browser, base + '/login', {'csrf_token': _token(page), 'username': name,
                                                    'password': password, 'next': '/'})
    except urlrequest.HTTPError as error:
        if error.code in (401, 403):
            raise Refused('sign-in refused') from None
        raise
    if urlparse.urlsplit(where).path.rstrip('/').endswith('/login'):
        raise Refused('sign-in refused')
    try:
        _, form = _call(browser, base + '/admin/user/new')
    except urlrequest.HTTPError as error:
        if error.code == 403:
            raise Refused('not an administrator') from None
        raise
    return form


def is_admin(name, password, base=None):
    """True or False for a Library sign-in; None when Calibre-Web could not say."""
    base = (base or os.environ.get('KOTIBOT_CALIBRE_URL') or '').rstrip('/')
    if not base:
        return None
    try:
        _admin_form(_browser(), base, name, password)
    except Refused as error:
        return False if str(error) == 'not an administrator' else None
    except OSError:
        return None
    return True


def create(base, admin_name, admin_password, email, *, browser=None):
    """The new account's password. Raises Refused, or OSError when Calibre-Web does not answer."""
    browser = browser or _browser()
    form = _admin_form(browser, base, admin_name, admin_password)
    password = new_password()
    fields = {'csrf_token': _token(form), 'name': email, 'email': email, 'password': password,
              'locale': 'en', 'default_language': 'all', 'kindle_mail': ''}
    fields.update({name: 'on' for name in re.findall(r'name="(show_[A-Za-z0-9_]+)"', form)})
    fields.update({role: 'on' for role in ROLES})
    _call(browser, base + '/admin/user/new', fields)
    # Calibre-Web answers a refused form with a page too, so only the new sign-in working proves it.
    token = base64.b64encode(f'{email}:{password}'.encode()).decode()
    try:
        with _browser().open(urlrequest.Request(base + '/opds/shelfindex',
                                                headers={'Authorization': 'Basic ' + token}), timeout=TIMEOUT):
            pass
    except urlrequest.HTTPError as error:
        if error.code in (401, 403):
            raise Refused('account not made') from None
        raise
    return password


def _admin_sign_ins(users):
    """Saved Library sign-ins that may belong to the Calibre-Web administrator, an Admin's own first."""
    try:
        saved = parse_accounts(app_sign_ins.read(CREDENTIAL, with_shared=False))
    except Exception:
        saved = {}
    found = [saved[email] for email, record in users.items()
             if email in saved and str(record.get('role') or '') == 'admin']
    common = app_sign_ins.shared(CREDENTIAL)
    if common:
        found.append((common['username'], common['password']))
    return found


def ensure(security, base=None, make=create):
    """Make the missing accounts. Returns the people who got one."""
    base = (base or os.environ.get('KOTIBOT_CALIBRE_URL') or '').rstrip('/')
    if not base or not _lock.acquire(blocking=False):
        return []
    made = []
    try:
        users = security.dashboard_users()
        waiting = [email for email, record in users.items()
                   if saved_access(record.get('service_access')).get('books') == 'isolated'
                   and not app_sign_ins.connected(CREDENTIAL, email)]
        if not waiting:
            return []
        admins = _admin_sign_ins(users)
        for email in waiting:
            for entry in admins:
                name, password = entry
                try:
                    secret = make(base, name, password, email)
                except Refused as error:
                    LOGGER.warning('Library account not made: %s', error)
                    continue
                except OSError:
                    LOGGER.warning('Library account not made: Calibre-Web did not answer')
                    return made
                app_sign_ins.store(CREDENTIAL, email, {'username': email, 'password': secret})
                security.audit('library_account_made', status=200)
                made.append(email)
                break
        return made
    finally:
        _lock.release()


def ensure_later(security):
    """The same, without making the person's page wait."""
    Thread(target=ensure, args=(security,), daemon=True, name='library-accounts').start()
