import hashlib
import hmac
import re
import secrets
import string
import unicodedata
from datetime import timedelta
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone
from .models import Attempt, Invitation
from .services import normalize_access


# A typed code opens the shared logins, so it is long enough that guessing one is out of reach.
CODE_LENGTH = 6


def clean_code(code):
    """A code as typed: spaces and hyphens (the page shows it as 3 + 3) are ignored."""
    return re.sub(r'[\s-]', '', str(code))


def code_digest(code):
    return hmac.new(settings.SECRET_KEY.encode(), clean_code(code).upper().encode(), hashlib.sha256).hexdigest()


def issue(name, role, services, issuer=None):
    name = name.strip()
    # Control (Cc) and format (Cf) characters, such as DEL or right-to-left overrides, can hide or disguise a name on screen.
    if not name or len(name) > 80 or any(unicodedata.category(c) in ('Cc', 'Cf') for c in name):
        raise ValidationError('Enter a name of 1–80 characters.')
    if role not in ('admin', 'user'):
        raise ValidationError('Choose Admin or User.')
    services = normalize_access(services)
    if services.get('passwords') == 'isolated' and len(name) > 50:
        raise ValidationError('Password Manager names must be 50 characters or fewer.')
    # An invitation that ran out no longer keeps the key to its shared logins.
    Invitation.objects.filter(expires_at__lte=timezone.now()).exclude(shared_secret='').update(shared_sealed='', shared_secret='')
    for _ in range(100):
        code = ''.join(secrets.choice(string.ascii_uppercase + string.digits) for _ in range(CODE_LENGTH))
        try:
            with transaction.atomic():
                invitation = Invitation.objects.create(
                    digest=code_digest(code), name=name, role=role, services=services,
                    created_by=issuer, expires_at=timezone.now() + timedelta(minutes=30),
                )
            return invitation, code
        except IntegrityError:
            continue
    raise ValidationError('Could not issue a code. Try again.')


def find_valid(code):
    code = clean_code(code)
    if not re.fullmatch('[A-Za-z0-9]{%d}' % CODE_LENGTH, code, flags=re.ASCII):
        raise ValidationError('Invalid or expired invitation code.')
    invitation = Invitation.objects.filter(
        digest=code_digest(code), used_at=None, expires_at__gt=timezone.now(),
    ).first()
    if not invitation:
        raise ValidationError('Invalid or expired invitation code.')
    return invitation


def cancel(code):
    """End an open invitation now. Its shared-login key goes with it."""
    code = clean_code(code)
    if not re.fullmatch('[A-Za-z0-9]{%d}' % CODE_LENGTH, code, flags=re.ASCII):
        raise ValidationError('That invitation is no longer open.')
    done = Invitation.objects.filter(digest=code_digest(code), used_at=None, expires_at__gt=timezone.now()).update(
        expires_at=timezone.now(), shared_sealed='', shared_secret='')
    if not done:
        raise ValidationError('That invitation is no longer open.')


def record_progress(invitation_id, key, state):
    """Remember how far one service account got, for the Admin's invitation screen."""
    with transaction.atomic():
        invitation = Invitation.objects.select_for_update().get(pk=invitation_id)
        invitation.progress = {**invitation.progress, key: state}
        invitation.save(update_fields=['progress'])


def status(code):
    """Where an invitation stands: still open, joined, or ended, and each service account's state."""
    from .services import ADAPTERS, is_open
    code = clean_code(code)
    if not re.fullmatch('[A-Za-z0-9]{%d}' % CODE_LENGTH, code, flags=re.ASCII):
        raise ValidationError('That invitation is not known.')
    invitation = Invitation.objects.filter(digest=code_digest(code)).first()
    if invitation is None:
        raise ValidationError('That invitation is not known.')
    wanted = [key for key, mode in invitation.services.items() if mode != 'none' and not is_open(key)]
    wanted.sort(key=lambda key: key == 'passwords')
    services = {key: invitation.progress.get(key, 'waiting') for key in wanted}
    if invitation.used_at:
        state = 'joined'
    elif invitation.expires_at <= timezone.now():
        state = 'ended'
    else:
        state = 'open'
    return {'state': state, 'services': services}


def rate_limit(request, action):
    # Bound IP is supplied by trusted Caddy, never a client-controlled XFF chain.
    ip = request.META.get('HTTP_X_PIVAULT_CLIENT_IP', request.META.get('REMOTE_ADDR', ''))
    scope = hmac.new(settings.SECRET_KEY.encode(), f'{action}:{ip}'.encode(), hashlib.sha256).hexdigest()
    now = timezone.now()
    cutoff = now - timedelta(minutes=30)
    # Per device only: a shared cap would let one misbehaving device lock everyone out.
    with transaction.atomic():
        Attempt.objects.filter(at__lt=cutoff).delete()
        if Attempt.objects.filter(scope=scope, at__gte=cutoff).count() >= 12:
            return False
        Attempt.objects.create(scope=scope, at=now)
    return True


def attach_shared(code, issuer, sealed):
    """Store the admin's sealed shared logins on an open invitation. The server never receives their key."""
    from .integrations.vaultwarden import enc_string
    from .services import SHARED_LOGIN
    invitation = Invitation.objects.filter(
        digest=code_digest(code), used_at=None, expires_at__gt=timezone.now(), created_by=issuer,
    ).first()
    if not invitation:
        raise ValidationError('That invitation is no longer open. Create a new one.')
    services = invitation.services or {}
    if not any(services.get(key) == 'shared' for key in SHARED_LOGIN):
        raise ValidationError('This invitation has no shared logins to copy.')
    if services.get('passwords') != 'isolated':
        raise ValidationError('Shared logins are copied into the Password Manager, which this invitation does not use.')
    if not isinstance(sealed, str):
        raise ValidationError('The sealed shared logins are invalid.')
    enc_string(sealed, 8192)
    invitation.shared_sealed = sealed
    invitation.save(update_fields=['shared_sealed'])
    return invitation
