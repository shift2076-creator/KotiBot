"""Joining: check the invitation, plan the vault, make every service account, then hand back what KotiBot needs.

The caller (KotiBot's join routes) owns the password hash and the sign-in; this module never sees a session.
"""
import json
import logging
import re

from itsdangerous import BadSignature, URLSafeTimedSerializer

from . import invitations
from .enrollment import Person, SetupConfigurationError, enrollment_person, manifest_for, plan_identity
from .errors import AccountError
from .integrations.native_http import NativeError
from .integrations.vaultwarden import validate_bundle
from .services import ADAPTERS, SIGN_IN, SHARED_LOGIN, provision, rollback_accounts
from .setup_logging import event

PLAN_SALT = 'vault-plan'
PLAN_LIFE = 300
_signer = {'secret': None}


def configure(secret):
    _signer['secret'] = secret


def _serializer():
    return URLSafeTimedSerializer(_signer['secret'], salt=PLAN_SALT)


def _email(value):
    email = str(value or '').strip().lower()
    if not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', email) or len(email) > 254:
        raise AccountError('Enter a valid email address.')
    return email


def _invited(code, email):
    invitation = invitations.find_valid(code)
    if invitation['email'] and invitation['email'] != email:
        raise AccountError('This invitation is for a different email address.')
    return invitation


def plan(code, email):
    """What the browser must build before joining: nothing, or the vault's entries and a short-lived token."""
    email = _email(email)
    invitation = _invited(code, email)
    person = enrollment_person(invitation, email)
    if person.service_access.get('passwords', 'none') == 'none':
        return {'vault_required': False}
    if len(person.display_name) > 50:
        raise AccountError('Password Manager names must be 50 characters or fewer.')
    manifest = manifest_for(person, invitation)
    shared = any(value.get('shared') for value in manifest.values())
    if shared and not invitation['shared_sealed']:
        raise AccountError('The shared logins have not been copied for this invitation yet. Ask the admin to finish step 4.')
    token = _serializer().dumps(plan_identity(invitation, person, manifest))
    return {'vault_required': True, 'items': manifest, 'token': token,
            'shared': invitation['shared_sealed'] if shared else '',
            'key': invitation['shared_secret'] if shared else ''}


def vault_bundle(invitation, person, password, posted):
    """The browser's encrypted vault, checked against the plan the server made. None when there is no vault."""
    adapter = ADAPTERS.get('passwords')
    if person.service_access.get('passwords', 'none') == 'none' or not getattr(adapter, 'requires_browser_bundle', False):
        return None
    try:
        if not posted or len(posted) > 65536:
            raise ValueError()
        value = json.loads(posted)
        payload = _serializer().loads(value['token'], max_age=PLAN_LIFE)
        manifest = manifest_for(person, invitation)
        if payload != plan_identity(invitation, person, manifest):
            raise ValueError()
        return validate_bundle(value['bundle'], password, person.email, manifest)
    except (ValueError, TypeError, KeyError, BadSignature):
        raise AccountError('Could not validate the encrypted vault setup. Enable JavaScript and try joining again.') from None


def create_sign_in(person, created, notify):
    """The person's Pocket ID account and passkey link. A problem goes to the Admin, never to them:
    every app still has its password."""
    accounts = SIGN_IN.get('pocket_id')
    if not accounts:
        return ''
    try:
        receipt, link = accounts.create(person)
    except NativeError as error:
        event('sign_in_account_failed', service='sign-in', error=error, level=logging.ERROR)
        notify('Pocket ID account needed',
               'A person joined but their Pocket ID account could not be made. Add it in Pocket ID.', {})
        return ''
    if receipt is not None:
        created.append(receipt)
    return link


class Joined:
    def __init__(self, person, created, passkey_link, invitation):
        self.person, self.created, self.passkey_link, self.invitation = person, created, passkey_link, invitation


def join(code, email, password, confirm, posted_bundle, *, ip, save, notify, check=lambda person, password: None):
    """Make the person's accounts. ``save(person)`` stores the KotiBot account and may refuse; if it does,
    every service account made so far is taken back and the invitation is given back too.

    Raises AccountError; the error carries ``cleanup_failures`` when something could not be taken back.
    """
    if not invitations.rate_limit(ip, 'join'):
        error = AccountError('Too many attempts. Try again later.', code=429)
        raise error
    email = _email(email)
    if password != confirm:
        raise AccountError('Passwords do not match.')
    if len(password) > 1024:
        raise AccountError('Email or password is too long.')
    invitation = invitations.find_valid(code)
    if invitation['email'] and invitation['email'] != email:
        raise AccountError('This invitation is for a different email address.')
    person = enrollment_person(invitation, email)
    # The password rules are KotiBot's own; refuse before anything is made.
    check(person, password)
    if not invitations.claim(invitation['id']):
        raise AccountError('Invalid or expired invitation code.')
    created, committed = [], False
    try:
        bundle = vault_bundle(invitation, person, password, posted_bundle)
        created = provision(person, password, vault_bundle=bundle,
                            progress=lambda key, state: invitations.record_progress(invitation['id'], key, state)) or []
        link = create_sign_in(person, created, notify)
        save(person)
        committed = True
        invitations.finish(invitation['id'])
        return Joined(person, created, link, invitation)
    except Exception as error:
        failures = list(getattr(error, 'cleanup_failures', []))
        if not committed:
            failures.extend(rollback_accounts(created))
            try:
                invitations.release(invitation['id'])
            except Exception as release_error:
                event('invitation_release_failed', error=release_error, level=logging.ERROR)
        if failures:
            notify('User setup needs review', 'Enrollment failed and a newly created service account needs cleanup.',
                   {'accounts': failures})
            failure = AccountError('Account setup failed; an admin must review incomplete service cleanup.')
            failure.cleanup_failures = failures
            raise failure from None
        raise
