"""Provision only configured native integrations, with compensating cleanup."""
import logging
from django.core.exceptions import ValidationError
from .setup_logging import event

SERVICES = (
    ('books', 'Books'), ('games', 'Games'), ('music', 'Music'), ('videos', 'Videos'),
    ('documents', 'Documents'), ('wiki', 'Offline Wiki'),
    ('passwords', 'Password Manager'), ('photos', 'Photos'),
)
ADAPTERS = {}
# Pocket ID, once the installer has given the portal its key. Not a service: everyone who joins gets one.
SIGN_IN = {}
# Tools with no per-user account. Access is either shared or none; there is no account to create.
OPEN_SERVICES = ('books', 'games', 'wiki')
# Password Manager is per user or left off. Only applies once the tool is configured.
FIXED_MODES = {'passwords': 'isolated'}
# Tools that start on Shared in a new invitation. Admins can still choose No access for them on Add user.
SHARED_BY_DEFAULT = ('books', 'games', 'videos', 'wiki')
# Shared services use one login for everyone. The admin's vault holds it, and joining copies it into each new vault.
# Nothing is created per person for these. Videos is shared or none; Music and Photos are shared or per user.
SHARED_LOGIN = ('books', 'games', 'music', 'videos', 'photos')


def fixed_mode(key):
    if key in FIXED_MODES and (key in ADAPTERS or is_open(key)):
        return FIXED_MODES[key]
    return None


def default_mode(key):
    # Only the listed tools start on Shared. Documents and Photos start on No access, even when unconfigured.
    if key in SHARED_BY_DEFAULT and (is_open(key) or key in ADAPTERS):
        return 'shared'
    # Password Manager is Individual unless the admin chose No access.
    if key == 'passwords' and key in ADAPTERS:
        return 'isolated'
    return 'none'
# Group and app name for each row on Add user.
CATEGORY_ORDER = ('Entertainment', 'Knowledge', 'Home Tools', 'Tools')
SERVICE_DETAILS = {
    'books': ('Entertainment', 'Calibre-Web'), 'games': ('Entertainment', 'RetroAssembly'),
    'music': ('Entertainment', 'Navidrome'), 'videos': ('Entertainment', 'Jellyfin'),
    'documents': ('Knowledge', 'Paperless-ngx'), 'wiki': ('Knowledge', 'Kiwix'),
    'photos': ('Home Tools', 'Lychee'),
    'passwords': ('Tools', 'Vaultwarden'),
}


def is_open(key):
    return key in OPEN_SERVICES and key not in ADAPTERS


def normalize_access(values):
    if not isinstance(values, dict):
        raise ValidationError('Invalid service access.')
    if set(values) - {key for key, _ in SERVICES}:
        raise ValidationError('Unknown service.')
    result = {}
    for key, label in SERVICES:
        mode = values.get(key, default_mode(key))
        if mode not in ('shared', 'isolated', 'none'):
            raise ValidationError('Invalid service access.')
        fixed = fixed_mode(key)
        if fixed:
            if mode not in ('none', fixed):
                raise ValidationError(f'{label}: {mode} is not available.')
            result[key] = mode
            continue
        if is_open(key):
            # KotiBot makes each person's own Library account after they join; nothing to create here.
            if mode not in (('shared', 'isolated', 'none') if key == 'books' else ('shared', 'none')):
                raise ValidationError(f'{label}: {mode} is not available.')
            result[key] = mode
            continue
        adapter = ADAPTERS.get(key)
        if mode != 'none' and (not adapter or mode not in adapter.modes):
            raise ValidationError(f'{label}: {mode} integration is not configured.')
        result[key] = mode
    return result


def provision(user, password, vault_bundle=None, progress=None):
    # Native credentials must exist before their encrypted vault entries are saved.
    created = []
    service = None
    try:
        ordered = [(key, mode) for key, mode in user.service_access.items() if key != 'passwords']
        ordered.append(('passwords', user.service_access.get('passwords', 'none')))
        for key, mode in ordered:
            service = key
            if mode == 'none':
                event('service_skipped', service=key, mode=mode)
                continue
            if is_open(key):
                continue  # Open tools have no account to create.
            event('service_started', service=key, mode=mode)
            adapter = ADAPTERS.get(key)
            if not adapter or mode not in adapter.modes:
                raise ValidationError('A required service integration is unavailable.')
            kwargs = {'user': user, 'password': password, 'mode': mode}
            if getattr(adapter, 'requires_browser_bundle', False):
                kwargs['bundle'] = vault_bundle
            receipt = adapter.provision(**kwargs)
            if receipt is not None:
                created.append(receipt)
            event('service_succeeded', service=key, mode=mode)
            if progress:
                progress(key, 'created')
    except Exception as error:
        event('service_failed', service=service, error=error, level=logging.ERROR)
        if progress and service:
            progress(service, 'failed')
        failures = list(getattr(error, 'cleanup_failures', []))
        failures.extend(rollback_accounts(created))
        if failures:
            failure = ValidationError('Account setup failed; an admin must review incomplete service cleanup.')
            failure.cleanup_failures = failures
            raise failure from None
        raise
    return created


def rollback_accounts(created):
    """Compensate when provisioning or the identity transaction fails."""
    failures = []
    for receipt in reversed(created):
        event('cleanup_started', service=receipt.service)
        try:
            receipt.rollback()
            event('cleanup_succeeded', service=receipt.service)
        except Exception as error:
            event('cleanup_failed', service=receipt.service, error=error, level=logging.ERROR)
            failures.append({'service': receipt.service, 'native_id': receipt.native_id})
    return failures
