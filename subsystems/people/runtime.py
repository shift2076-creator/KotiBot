"""Load private, installer-owned integration configuration. No secrets reach forms."""
import json
from pathlib import Path
from urllib.parse import urlsplit

PUBLIC_URLS = {}


def configure(config_path, public_origin):
    """Read the installer's private config file and set up the adapters. Nothing secret reaches a form."""
    PUBLIC_URLS['pivault'] = public_origin + '/users/sign-in'
    if not config_path:
        return
    config = json.loads(Path(config_path).read_text())
    from .services import ADAPTERS, SIGN_IN
    from .integrations.pocket_id import PocketIdAccounts
    from .integrations.vaultwarden import VaultwardenAdapter
    from .integrations.jellyfin import JellyfinAdapter
    from .integrations.navidrome import NavidromeAdapter
    from .integrations.paperless import PaperlessAdapter
    from .integrations.lychee import LycheeAdapter
    for key, value in config.get('public_urls', {}).items():
        parsed = urlsplit(value)
        if parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ValueError('Native client links require an HTTPS address.')
        PUBLIC_URLS[key] = value
    sign_in = config.get('pocket_id')
    if sign_in:
        SIGN_IN['pocket_id'] = PocketIdAccounts(sign_in['origin'], sign_in['api_key'])
    vault = config.get('vaultwarden')
    if vault:
        ADAPTERS['passwords'] = VaultwardenAdapter(vault['origin'], vault['admin_token'], PUBLIC_URLS['passwords'])
    music = config.get('navidrome')
    if music:
        ADAPTERS['music'] = NavidromeAdapter(music['origin'], music['admin_username'],
            music['admin_password'], library_ids=music.get('library_ids'),
            private_root=music.get('private_root'))
    documents = config.get('paperless')
    if documents:
        ADAPTERS['documents'] = PaperlessAdapter(documents['origin'], documents['admin_token'])
    photos = config.get('lychee')
    if photos:
        ADAPTERS['photos'] = LycheeAdapter(photos['origin'], photos['admin_token'])
    video = config.get('jellyfin')
    if video:
        ADAPTERS['videos'] = JellyfinAdapter(video['origin'], video['api_key'])


def credential_plan(user, shared_keys=None):
    from .services import SERVICES, ADAPTERS
    result = {'pivault': {'name': 'PiVault', 'username': user.email, 'uri': PUBLIC_URLS['pivault']}}
    from .services import SHARED_LOGIN
    for key, label in SERVICES:
        mode = user.service_access.get(key, 'none')
        if mode == 'none':
            continue
        if mode == 'shared' and key in SHARED_LOGIN:
            if shared_keys is not None and key not in shared_keys:
                continue
            # The login itself comes from the admin's sealed copy; only its name is fixed here.
            result[key] = {'name': 'PiVault ' + label, 'shared': True}
            continue
        adapter = ADAPTERS.get(key)
        method = getattr(adapter, 'credential_username', None)
        if not method:
            continue
        username = method(user)
        if username is None:
            continue
        if key not in PUBLIC_URLS:
            from .errors import AccountError
            raise AccountError(label + ' needs its HTTPS client address configured.')
        result[key] = {'name': 'PiVault ' + label, 'username': username, 'uri': PUBLIC_URLS[key]}
    return result
