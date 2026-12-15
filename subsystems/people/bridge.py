"""What KotiBot's Add User asks for: the services on offer, and to make, cancel or check an invitation."""
import base64
import io
import re
from urllib.parse import quote

import qrcode
import qrcode.image.svg

from . import invitations
from .errors import AccountError
from .integrations.vaultwarden import enc_string
from .services import ADAPTERS, SERVICES, SHARED_LOGIN, fixed_mode, is_open, normalize_access


def offered():
    """What each service can give one person, as this server is set up."""
    modes = {}
    for key, _ in SERVICES:
        adapter = ADAPTERS.get(key)
        if fixed_mode(key):
            modes[key] = [fixed_mode(key)]
        elif adapter:
            modes[key] = list(adapter.modes)
        elif is_open(key):
            modes[key] = ['shared', 'isolated'] if key == 'books' else ['shared']
        else:
            modes[key] = []
    return modes


def create(body, join_url, issuer=''):
    name, services = body.get('name'), body.get('services')
    sealed, secret, keys = body.get('sealed', ''), body.get('key', ''), body.get('shared_keys', [])
    if not isinstance(name, str) or not isinstance(services, dict):
        raise AccountError('Invalid invitation.')
    if (not isinstance(keys, list) or set(keys) - set(SHARED_LOGIN)
            or not isinstance(sealed, str) or not isinstance(secret, str) or bool(keys) != bool(sealed)):
        raise AccountError('Invalid shared logins.')
    if keys:
        enc_string(sealed, 8192)
        if not re.fullmatch('[A-Za-z0-9_-]{43}', secret):
            raise AccountError('Invalid shared logins.')
    access = normalize_access(services)
    email = str(body.get('email') or '').strip().lower()
    if email and (len(email) > 254 or not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', email)):
        raise AccountError('Enter a valid email address.')
    invitation, code = invitations.issue(name, body.get('role', 'user'), services, issuer=issuer, email=email)
    # Only the logins KotiBot sealed are copied; a shared service it holds no login for is left out.
    shared = [key for key in keys if access.get(key) == 'shared']
    if shared:
        # The key stays with the invitation until the person joins or it runs out, so a typed code opens the
        # shared logins exactly as the QR code does.
        invitations.attach(invitation['id'], shared_keys=shared, sealed=sealed, secret=secret)
    # Everything after "#" stays in the new person's browser and is never sent back to this server.
    link = join_url + '#c=' + code + '&n=' + quote(invitation['name'], safe='')
    if email:
        link += '&e=' + quote(email, safe='')
    output = io.BytesIO()
    qrcode.make(link, image_factory=qrcode.image.svg.SvgPathImage, box_size=5, border=4).save(output)
    return {'code': code, 'join_url': join_url, 'qr': base64.b64encode(output.getvalue()).decode(), 'minutes': 30}


def handle(body, join_url, issuer=''):
    """GET (body None) or POST, in the shape the portal bridge answered."""
    if body is None:
        return {'modes': offered()}
    if 'status' in body:
        return invitations.status(str(body['status']), is_open)
    if 'cancel' in body:
        invitations.cancel(str(body['cancel']))
        return {'ok': True}
    return create(body, join_url, issuer)
