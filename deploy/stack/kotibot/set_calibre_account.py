#!/usr/bin/env python3
"""Give one KotiBot user a Calibre-Web sign-in for the Home page Library card.

Run on the Pi:  sudo python3 set_calibre_account.py

Asks for the KotiBot email, then that person's Calibre-Web user name and
password (hidden), checks them against Calibre-Web and only then writes the
`calibre-accounts` credential (mode 600, owner 1000). An empty user name removes
the entry. Nothing secret is printed or taken from the command line.
"""
import base64
import getpass
import json
import os
import sys
import tempfile
from urllib import error as urlerror
from urllib import request as urlrequest

PATH = '/srv/disk1/kotibot/credentials/calibre-accounts'
CALIBRE = 'http://172.18.0.1:8083'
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


def check(username, password, base=CALIBRE):
    token = base64.b64encode(('%s:%s' % (username, password)).encode()).decode()
    request = urlrequest.Request(base + '/opds/shelfindex', headers={'Authorization': 'Basic ' + token})
    try:
        with urlrequest.urlopen(request, timeout=10) as response:
            return response.status == 200
    except urlerror.HTTPError as problem:
        if problem.code == 401:
            return False
        raise


def write(path, text, owner=OWNER):
    handle, temporary = tempfile.mkstemp(dir=os.path.dirname(path), prefix='.calibre-')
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
    username = input('Calibre-Web user name (empty removes this person): ').strip()
    password = ''
    if username:
        if ':' in username:
            sys.exit('A user name with ":" cannot be used. Nothing changed.')
        password = getpass.getpass('Calibre-Web password: ')
        print('Checking with Calibre-Web (up to 10 s)...', flush=True)
        try:
            good = check(username, password)
        except (urlerror.URLError, OSError) as problem:
            sys.exit('Calibre-Web did not answer (%s). Nothing changed.' % type(problem).__name__)
        if not good:
            sys.exit('Calibre-Web refused that sign-in. Nothing changed.')
    try:
        with open(PATH) as stream:
            old = stream.read()
    except FileNotFoundError:
        old = ''
    write(PATH, merge(old, email, username, password))
    print('Saved.' if username else 'Removed.', 'The Home card follows within a minute; reload the page.')


if __name__ == '__main__':
    main()
