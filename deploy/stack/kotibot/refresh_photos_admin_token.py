#!/usr/bin/env python3
"""Give KotiBot a working Photos (Lychee) administrator token again.

Run on the Pi, from the repository checkout, with sudo. It asks (hidden) for the Photos `admin` password, signs in
the way the Photos page does, and takes a new API token. Lychee keeps one token per account, so the new one replaces
the old everywhere KotiBot holds it:

  native.json                 lychee.admin_token
  your own saved Photos card  (the one own sign-in in the file, or the one named with --own EMAIL)
  any saved Photos entry that held the old token (for example the shared one)

No password or token is printed. Restart KotiBot afterwards (sudo docker restart kotibot).
"""
import argparse
import getpass
import json
import os
import sys
import tempfile
from pathlib import Path

NATIVE = '/srv/pi-server/config/users/native.json'
SIGN_INS = '/srv/disk1/kotibot/data/protected/app_sign_ins/accounts.json'
PHOTOS = 'http://172.18.0.1:8002'
USER = 'admin'
CREDENTIAL = 'photos-accounts'
SHARED = 'shared'
OWNER = 1000


def replace_tokens(data, old, new, own=None):
    """(the sign-in data with the token swapped, the number of entries changed). `own` is a KotiBot email or None."""
    changed = 0
    group = data.get(CREDENTIAL)
    if isinstance(group, dict):
        for key, entry in group.items():
            if isinstance(entry, dict) and (key == own or (old and entry.get('token') == old)):
                entry['token'] = new
                changed += 1
    shared = (data.get(SHARED) or {}).get(CREDENTIAL)
    if isinstance(shared, dict) and old and shared.get('token') == old:
        shared['token'] = new
        changed += 1
    return data, changed


def own_email(data, named=None):
    """The one own Photos sign-in, or the named one; raises when it is not clear which."""
    keys = [key for key, entry in (data.get(CREDENTIAL) or {}).items() if isinstance(entry, dict)]
    if named:
        if named not in keys:
            raise ValueError('no saved Photos sign-in for that email')
        return named
    if len(keys) == 1:
        return keys[0]
    raise ValueError('more than one saved Photos sign-in: name yours with --own EMAIL' if keys else '')


def write(path, text, owner=OWNER):
    handle, temporary = tempfile.mkstemp(dir=os.path.dirname(path), prefix='.refresh-')
    try:
        with os.fdopen(handle, 'w', encoding='utf-8') as stream:
            stream.write(text)
        os.chmod(temporary, 0o600)
        if owner is not None:
            os.chown(temporary, owner, owner)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def main(argv=None, token_for=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--own', help='your KotiBot sign-in email, when more than one is saved')
    args = parser.parse_args(argv)
    native = json.loads(Path(NATIVE).read_text())
    lychee = native.get('lychee')
    if not isinstance(lychee, dict):
        sys.exit('native.json has no lychee section')
    data = json.loads(Path(SIGN_INS).read_text())
    try:
        own = own_email(data, args.own)
    except ValueError as problem:
        sys.exit(str(problem) or 'no saved Photos sign-in found: nothing to update')
    password = getpass.getpass(f'Photos: password for {USER}: ')
    if not password:
        sys.exit('No password given; nothing changed.')
    if token_for is None:
        sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
        from subsystems.people.integrations.lychee import api_token as token_for
    try:
        token = token_for(PHOTOS, USER, password)
    except Exception as problem:
        sys.exit(f'Photos did not accept that sign-in ({type(problem).__name__}); nothing changed.')
    old = str(lychee.get('admin_token') or '')
    lychee['admin_token'] = token
    data, changed = replace_tokens(data, old, token, own)
    write(SIGN_INS, json.dumps(data))
    write(NATIVE, json.dumps(native, indent=2) + '\n')
    print(f'native.json: Photos administrator token updated\nKotiBot sign-ins: {changed} Photos entr{"y" if changed == 1 else "ies"} updated')
    print('Restart KotiBot:  sudo docker restart kotibot')


if __name__ == '__main__':
    main()
