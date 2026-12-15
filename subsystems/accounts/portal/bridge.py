"""KotiBot's Add User asks for invitations here, so the Admin never leaves KotiBot.

KotiBot proves itself with a key it writes to the notifications folder both containers already share.
Anything able to read that folder could already hand KotiBot accounts, so this adds no new trust.
"""
import base64
import hmac
import io
import json
import logging
import re

import qrcode
import qrcode.image.svg
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods
from urllib.parse import quote

from .integrations.vaultwarden import enc_string
from .invitations import cancel as cancel_invitation, issue, status as invitation_status
from .notifications import root
from .services import ADAPTERS, SERVICES, SHARED_LOGIN, fixed_mode, is_open, normalize_access
from .setup_logging import event

KEY_FILE = 'bridge.key'


def _allowed(request):
    try:
        key = (root() / KEY_FILE).read_text().strip()
    except OSError:
        return False
    sent = request.headers.get('Authorization', '')
    return len(key) >= 32 and hmac.compare_digest(sent.encode(), ('Bearer ' + key).encode())


def offered():
    """What each service can give one person, as this portal is set up."""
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


def create(body):
    name, services = body.get('name'), body.get('services')
    sealed, secret, keys = body.get('sealed', ''), body.get('key', ''), body.get('shared_keys', [])
    if not isinstance(name, str) or not isinstance(services, dict):
        raise ValidationError('Invalid invitation.')
    if (not isinstance(keys, list) or set(keys) - set(SHARED_LOGIN)
            or not isinstance(sealed, str) or not isinstance(secret, str) or bool(keys) != bool(sealed)):
        raise ValidationError('Invalid shared logins.')
    if keys:
        enc_string(sealed, 8192)
        if not re.fullmatch('[A-Za-z0-9_-]{43}', secret):
            raise ValidationError('Invalid shared logins.')
    access = normalize_access(services)
    role = body.get('role', 'user')
    email = str(body.get('email') or '').strip().lower()
    if email:
        validate_email(email)
        if len(email) > 254:
            raise ValidationError('Email is too long.')
    invitation, code = issue(name, role, services)
    invitation.email = email
    # Only the logins KotiBot sealed are copied; a shared service it holds no login for is left out.
    invitation.shared_keys = [key for key in keys if access.get(key) == 'shared']
    invitation.shared_sealed = sealed if invitation.shared_keys else ''
    # The key stays with the invitation until the person joins or it runs out: the code opens the shared logins
    # exactly as the QR code does.
    invitation.shared_secret = secret if invitation.shared_keys else ''
    invitation.save(update_fields=['shared_keys', 'shared_sealed', 'shared_secret', 'email'])
    # Everything after "#" stays in the new person's browser and is never sent back to this server.
    link = settings.JOIN_URL + '#c=' + code + '&n=' + quote(invitation.name, safe='')
    if email:
        link += '&e=' + quote(email, safe='')
    output = io.BytesIO()
    qrcode.make(link, image_factory=qrcode.image.svg.SvgPathImage, box_size=5, border=4).save(output)
    return {'code': code, 'join_url': settings.JOIN_URL, 'qr': base64.b64encode(output.getvalue()).decode(),
            'minutes': 30}


@csrf_exempt
@require_http_methods(['GET', 'POST'])
@sensitive_post_parameters()
def invite(request):
    if not _allowed(request):
        return JsonResponse({'error': 'Not allowed.'}, status=403)
    if request.method == 'GET':
        return JsonResponse({'modes': offered()})
    try:
        body = json.loads(request.body or b'{}')
        if not isinstance(body, dict):
            raise ValidationError('Invalid invitation.')
        if 'status' in body:
            return JsonResponse(invitation_status(str(body['status'])))
        if 'cancel' in body:
            cancel_invitation(str(body['cancel']))
            event('invitation_cancelled', stage='invitation', status=200)
            return JsonResponse({'ok': True})
        result = create(body)
    except ValidationError as error:
        return JsonResponse({'error': ' '.join(error.messages)}, status=400)
    except ValueError:
        return JsonResponse({'error': 'Invalid invitation.'}, status=400)
    event('invitation_issued', stage='invitation', status=200)
    return JsonResponse(result)
