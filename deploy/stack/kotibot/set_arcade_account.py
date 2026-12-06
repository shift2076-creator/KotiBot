#!/usr/bin/env python3
"""Give one KotiBot user a RetroAssembly sign-in for the Home page Arcade card.

Run on the Pi:  sudo python3 set_arcade_account.py

Asks for the KotiBot email, then that person's RetroAssembly user name and
password (hidden), checks them against RetroAssembly and only then writes the
`arcade-accounts` credential (mode 600, owner 1000). An empty user name removes
the entry. Nothing secret is printed or taken from the command line.
"""
import getpass
import json
import os
import sys
import tempfile
from urllib import error as urlerror
from urllib import parse as urlparse
from urllib import request as urlrequest

PATH = '/srv/disk1/kotibot/credentials/arcade-accounts'
ARCADE = 'http://172.18.0.1:8001'
OWNER = 1000


def merge(text, email, username, password):
    """The new credential text. An empty user name removes the person."""
    data = json.loads(text) if text.strip() else {}
    if not isinstance(data, dict):
        raise ValueError('not a JSON object')
    data = {k: v for k, v in data.items() if k.strip().lower() != email}
    if username:
        data[email] = {'username': username, 'password': password}
    # One line: KotiBot refuses a text credential that spans several.
    return json.dumps(data) + '\n'


def check(username, password, base=ARCADE):
    """True when RetroAssembly accepts the sign-in."""
    body = urlparse.urlencode({'username': username, 'password': password}).encode()
    request = urlrequest.Request(base + '/api/v1/auth/login', data=body,
                                 headers={'Content-Type': 'application/x-www-form-urlencoded'})
    try:
        with urlrequest.urlopen(request, timeout=10) as response:
            return response.status == 200
    except urlerror.HTTPError as problem:
        if problem.code in (400, 401, 403):
            return False
        raise


def write(path, text, owner=OWNER):
    handle, temporary = tempfile.mkstemp(dir=os.path.dirname(path), prefix='.arcade-')
    try:
        with os.fdopen(handle, 'w') as stream:
            stream.write(text)
        os.chmod(temporary, 0o600)
        if owner is not None:
            os.chown(temporary, owner, owner)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def main():
    email = input('KotiBot account email: ').strip().lower()
    if '@' not in email:
        sys.exit('That is not an email address. Nothing changed.')
    username = input('RetroAssembly user name (empty removes this person): ').strip()
    password = ''
    if username:
        if ':' in username:
            sys.exit('A user name with ":" cannot be used. Nothing changed.')
        password = getpass.getpass('RetroAssembly password: ')
        print('Checking with RetroAssembly (up to 10 s)...', flush=True)
        try:
            good = check(username, password)
        except (urlerror.URLError, OSError) as problem:
            sys.exit('RetroAssembly did not answer (%s). Nothing changed.' % type(problem).__name__)
        if not good:
            sys.exit('RetroAssembly refused that sign-in. Nothing changed.')
    try:
        with open(PATH) as stream:
            old = stream.read()
    except FileNotFoundError:
        old = ''
    write(PATH, merge(old, email, username, password))
    print('Saved.' if username else 'Removed.', 'The Home card follows within a minute; reload the page.')


if __name__ == '__main__':
    main()
