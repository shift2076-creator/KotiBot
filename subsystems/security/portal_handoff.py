"""Take the accounts the portal hands over when someone joins (subsystems/accounts/portal/handoff.py).

An existing KotiBot account is never changed; it only gains sign-ins it does not have yet.
"""
import json
import logging
import os
from pathlib import Path

from flask import request

from server_core import app_sign_ins
from subsystems.media import library_accounts

LOGGER = logging.getLogger(__name__)
NOTIFICATIONS_ENVIRONMENT = 'KOTIBOT_PIVAULT_NOTIFICATIONS'
MAX_BYTES = 64 * 1024
CREDENTIALS = ('jukebox-accounts', 'paperless-tokens', 'photos-accounts')
# The places a newly joined person, or the Admin looking for them, arrives first.
PATHS = ('/login', '/auth/pocket-id/callback', '/api/security/dashboard-users')


def take(security):
    root = str(os.environ.get(NOTIFICATIONS_ENVIRONMENT) or '')
    folder = Path(root, 'handoff')
    if not root or not folder.is_dir():
        return
    for path in sorted(folder.glob('*.json')):
        try:
            if path.is_symlink() or path.stat().st_size > MAX_BYTES:
                path.unlink()
                continue
            data = json.loads(path.read_text(encoding='utf-8'))
            row, sign_ins = data['account'], data.get('sign_ins') or {}
            result = security.import_portal_accounts([row])
            email = str(row.get('email') or '').strip().lower()
            if email in result['imported']:
                # What the Admin chose for KotiBot's own pages when inviting them.
                home = security.claim_invite(email)
                if home:
                    security.set_dashboard_user_services(email, home)
            if email in security.state.get('dashboard_users', {}):
                for credential, entry in sign_ins.items():
                    if credential in CREDENTIALS and not app_sign_ins.connected(credential, email):
                        app_sign_ins.store(credential, email, entry)
            path.unlink()
            security.audit('portal_account_handed_over', status=200, imported=len(result['imported']))
        except (ValueError, KeyError, TypeError, AttributeError):
            LOGGER.warning('An account hand-off was not readable and was removed')
            path.unlink(missing_ok=True)
        except (OSError, RuntimeError):
            LOGGER.warning('An account hand-off could not be saved; it will be tried again')


def register_portal_handoff(app, security):
    @app.before_request
    def take_portal_handoffs():
        if request.path in PATHS:
            take(security)
            library_accounts.ensure_later(security)
