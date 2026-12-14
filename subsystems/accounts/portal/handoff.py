"""Hand a newly joined person to KotiBot, so nobody has to import or connect anything by hand.

One private file per join, in the notifications folder both containers already share. KotiBot takes it
and deletes it. It carries the portal's password hash and the app sign-ins made for this person.
"""
import json
import os
import tempfile

from .notifications import root
from .setup_logging import event


def publish(user, created):
    """Never fails a join: the account import in KotiBot still covers a missed hand-off."""
    temporary = None
    try:
        sign_ins = {}
        for receipt in created:
            if getattr(receipt, 'sign_in', None):
                credential, entry = receipt.sign_in
                sign_ins[credential] = entry
        row = {'email': user.email, 'display_name': user.display_name, 'role': user.role,
               'is_active': user.is_active, 'password_hash': user.password,
               'service_access': user.service_access, 'vault_user_id': user.vault_user_id}
        folder = root() / 'handoff'
        folder.mkdir(mode=0o700, exist_ok=True)
        handle, temporary = tempfile.mkstemp(dir=folder, prefix='.new-')
        with os.fdopen(handle, 'w') as stream:
            json.dump({'account': row, 'sign_ins': sign_ins}, stream)
        os.replace(temporary, folder / (os.path.basename(temporary)[5:] + '.json'))
        temporary = None
    except Exception as error:
        event('handoff_failed', error=error)
    finally:
        if temporary and os.path.exists(temporary):
            os.unlink(temporary)
