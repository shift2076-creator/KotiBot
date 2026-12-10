#!/usr/bin/env python3
"""Give one KotiBot user a Photos (Lychee) sign-in for the Home page Photo Album card.

Run on the Pi:  sudo python3 set_photos_account.py

Asks for the KotiBot email, then that person's Photos API token (hidden; in Photos:
the person's Profile, "API token"), checks it with Lychee and only then writes the
`photos-accounts` credential (mode 600, owner 1000). An empty token removes the
entry. Nothing secret is printed or taken from the command line.

A token can do whatever its account can, so use an account that only needs to look.
"""
import getpass
import json
import os
import sys
import tempfile
from urllib import error as urlerror
from urllib import request as urlrequest

PATH = '/srv/disk1/kotibot/credentials/photos-accounts'
PHOTOS = 'http://172.18.0.1:8002'
OWNER = 1000


def merge(text, email, token):
    """The new credential text. An empty token removes the person."""
    data = json.loads(text) if text.strip() else {}
    if not isinstance(data, dict):
        raise ValueError('not a JSON object')
    data = {k: v for k, v in data.items() if k.strip().lower() != email}
    if token:
        data[email] = {'token': token}
    # One line: KotiBot refuses a text credential that spans several.
    return json.dumps(data) + '\n'


def check(token, base=PHOTOS):
    """The Photos user name the token belongs to, or '' when Lychee refuses it."""
    request = urlrequest.Request(base + '/api/v2/Auth::user', headers={
        'Authorization': 'Bearer ' + token, 'Accept': 'application/json', 'Content-Type': 'application/json'})
    try:
        with urlrequest.urlopen(request, timeout=15) as response:
            reply = json.load(response)
    except urlerror.HTTPError as problem:
        if problem.code in (400, 401, 403):
            return ''
        raise
    return str(reply.get('username') or '') if isinstance(reply, dict) else ''


def write(path, text, owner=OWNER):
    handle, temporary = tempfile.mkstemp(dir=os.path.dirname(path), prefix='.photos-')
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
    token = getpass.getpass('Photos API token (hidden; empty removes this person): ').strip()
    name = ''
    if token:
        print('Checking with Photos (up to 15 s)...', flush=True)
        try:
            name = check(token)
        except (urlerror.URLError, OSError, ValueError) as problem:
            sys.exit('Photos did not answer (%s). Nothing changed.' % type(problem).__name__)
        if not name:
            sys.exit('Photos refused that token. Nothing changed.')
    try:
        with open(PATH) as stream:
            old = stream.read()
    except FileNotFoundError:
        old = ''
    write(PATH, merge(old, email, token))
    if token:
        print('Saved for the Photos user "%s". The Home card follows within a few minutes; reload the page.' % name)
    else:
        print('Removed.')


if __name__ == '__main__':
    main()
