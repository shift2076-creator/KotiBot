"""One server-owned enrollment policy for the browser plan and the final submission."""
from dataclasses import dataclass, field

from .errors import AccountError
from .runtime import PUBLIC_URLS
from .services import ADAPTERS, SERVICES, SHARED_LOGIN, default_mode, normalize_access


class SetupConfigurationError(AccountError):
    pass


@dataclass
class Person:
    """The few fields an adapter reads, and the two it fills in (the vault id and its items)."""
    email: str
    display_name: str
    role: str
    service_access: dict
    vault_user_id: str = ''
    vault_items: dict = field(default_factory=dict)


def enrollment_person(invitation, email):
    return Person(email=email, display_name=invitation['name'], role=invitation['role'],
                  service_access=normalize_access(invitation['services']))


def invitation_default(key):
    adapter = ADAPTERS.get(key)
    if key == 'passwords' and adapter and 'isolated' in adapter.modes:
        return 'isolated'
    return default_mode(key)


def credential_plan(person, shared_keys=None):
    """What goes into the new person's vault: one entry per service they were given."""
    result = {'pivault': {'name': 'PiVault', 'username': person.email, 'uri': PUBLIC_URLS['pivault']}}
    for key, label in SERVICES:
        mode = person.service_access.get(key, 'none')
        if mode == 'none':
            continue
        if mode == 'shared' and key in SHARED_LOGIN:
            if shared_keys is not None and key not in shared_keys:
                continue
            # The login itself comes from the admin's sealed copy; only its name is fixed here.
            result[key] = {'name': 'PiVault ' + label, 'shared': True}
            continue
        method = getattr(ADAPTERS.get(key), 'credential_username', None)
        if not method:
            continue
        username = method(person)
        if username is None:
            continue
        if key not in PUBLIC_URLS:
            raise AccountError(label + ' needs its HTTPS client address configured.')
        result[key] = {'name': 'PiVault ' + label, 'username': username, 'uri': PUBLIC_URLS[key]}
    return result


def manifest_for(person, invitation):
    try:
        return credential_plan(person, invitation['shared_keys'])
    except AccountError as error:
        raise SetupConfigurationError(error.message) from None


def plan_identity(invitation, person, manifest):
    return {'kind': 'invitation', 'invitation': invitation['id'], 'email': person.email, 'name': person.display_name,
            'role': person.role, 'access': person.service_access, 'items': manifest}
