#!/usr/bin/env python3
"""Give KotiBot its own Photos (Lychee) administrator, so nothing else can reset its token.

Run on the Pi, from the repository checkout, with sudo:

    sudo python3 deploy/stack/kotibot/set_photos_connect.py

Lychee keeps one API token per account, and signing in to take a token resets the previous one. KotiBot's
administrator token in native.json used to belong to your own Photos account, so connecting your own card
made it go stale. This makes a separate `kotibot-connect` administrator that only KotiBot's native.json uses.

Lychee only lets its Supporter Edition set the administrator flag through the API, so the account is made without it
and the flag is switched on in Photos' own database (the `users` table, one column, no other change).

It asks (hidden, twice) for a password for `kotibot-connect`: keep it in your password manager. It makes the
account when missing (an account that exists is reused, never reset), takes its token, checks the token can list
accounts, and only then writes it to native.json. No password or token is printed. Restart KotiBot afterwards.
"""
import getpass
import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from set_family_accounts import NATIVE, PHOTOS, call, reason, rows, write  # noqa: E402

USER = 'kotibot-connect'


def promote():
    """Switch on the administrator flag for the account in Photos' database, and say whether it is on."""
    def sql(statement):
        return subprocess.run(
            ['docker', 'exec', 'lychee-db', 'sh', '-c',
             f'mariadb -N -u"$MARIADB_USER" -p"$MARIADB_PASSWORD" "$MARIADB_DATABASE" -e "{statement}"'],
            capture_output=True, text=True, timeout=60)
    where = f"where username='{USER}'"
    if sql(f'update users set may_administrate=1 {where} limit 1').returncode != 0:
        return False
    done = sql(f'select may_administrate from users {where}')
    return done.returncode == 0 and done.stdout.split() == ['1']


def connect(password, native, send=call, token_for=None, base=PHOTOS, promote=promote):
    """Make the account if missing, take its token, prove it. Returns the token; raises RuntimeError with a reason."""
    admin = {'Authorization': 'Bearer ' + str((native.get('lychee') or {}).get('admin_token') or ''),
             'Accept': 'application/json'}
    status, users = send('GET', base + '/api/v2/UserManagement', headers=admin)
    if status != 200:
        raise RuntimeError(f'Lychee did not accept the current administrator token (HTTP {status}{reason(users)})')
    found = [row for row in rows(users) if isinstance(row, dict) and str(row.get('username', '')).casefold() == USER]
    if not found:
        status, made = send('POST', base + '/api/v2/UserManagement', {
            'username': USER, 'password': password, 'may_upload': True, 'may_edit_own_settings': True}, headers=admin)
        if status not in (200, 201):
            raise RuntimeError(f'Lychee would not create the account (HTTP {status}{reason(made)})')
    if not promote():
        raise RuntimeError(f'Photos would not make {USER} an administrator (its database refused the change)')
    if token_for is None:
        sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
        from subsystems.people.integrations.lychee import api_token as token_for
    try:
        token = token_for(base, USER, password)
    except Exception as problem:
        raise RuntimeError(f'Photos did not accept that password for {USER} ({type(problem).__name__})') from None
    check = {'Authorization': 'Bearer ' + token, 'Accept': 'application/json'}
    status, listing = send('GET', base + '/api/v2/UserManagement', headers=check)
    if status != 200 or not any(
            str(row.get('username', '')).casefold() == USER for row in rows(listing) if isinstance(row, dict)):
        raise RuntimeError(
            f'The new token cannot manage accounts (HTTP {status}{reason(listing)}): is {USER} an administrator?')
    return token


def main():
    native = json.loads(Path(NATIVE).read_text())
    if not isinstance(native.get('lychee'), dict):
        sys.exit('native.json has no lychee section')
    password = getpass.getpass(f'Photos: password for {USER}: ')
    if not password or getpass.getpass('Again: ') != password:
        sys.exit('No password, or the two differ; nothing changed.')
    try:
        token = connect(password, native)
    except RuntimeError as problem:
        sys.exit(f'Stopped, nothing saved: {problem}')
    native['lychee']['admin_token'] = token
    write(NATIVE, json.dumps(native, indent=2) + '\n')
    print(f'Photos: {USER} is the administrator KotiBot uses (native.json updated).')
    print('Restart KotiBot:  sudo docker restart kotibot')


if __name__ == '__main__':
    main()
