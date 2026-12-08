#!/usr/bin/env python3
"""Save the Jellyfin API key KotiBot's Videos page uses for folder changes and scans.

Run on the Pi:  sudo python3 set_jellyfin_api_key.py

Make the key in Jellyfin: Dashboard, API Keys, new key named KotiBot. Paste it at the hidden prompt. It is checked
against Jellyfin and only then written to the `jellyfin-api-key` credential (mode 600, owner 1000). An empty key
removes it. The key is never printed or taken from the command line. It gives full administration of Jellyfin;
revoke it on the same Jellyfin page.
"""
import getpass
import os
import re
import sys
import tempfile
from urllib import error as urlerror
from urllib import request as urlrequest

PATH = '/srv/disk1/kotibot/credentials/jellyfin-api-key'
JELLYFIN = 'http://172.18.0.1:8096'
OWNER = 1000


def valid(key):
    return bool(re.fullmatch(r'[0-9A-Za-z]{16,128}', key))


def check(key, base=JELLYFIN):
    """True when Jellyfin lets this key list the library folders (an administrator call)."""
    request = urlrequest.Request(base + '/Library/VirtualFolders',
                                 headers={'Authorization': 'MediaBrowser Token="%s"' % key})
    try:
        with urlrequest.urlopen(request, timeout=10) as response:
            return response.status == 200
    except urlerror.HTTPError as problem:
        if problem.code in (400, 401, 403):
            return False
        raise


def write(path, text, owner=OWNER):
    handle, temporary = tempfile.mkstemp(dir=os.path.dirname(path), prefix='.jellyfin-')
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
    key = getpass.getpass('Jellyfin API key (hidden; empty removes it): ').strip()
    if not key:
        if os.path.exists(PATH):
            os.unlink(PATH)
        print('Removed. Revoke the key in Jellyfin too.')
        return
    if not valid(key):
        sys.exit('That does not look like an API key. Nothing changed.')
    print('Checking with Jellyfin (up to 10 s)...', flush=True)
    try:
        good = check(key)
    except (urlerror.URLError, OSError) as problem:
        sys.exit('Jellyfin did not answer (%s). Nothing changed.' % type(problem).__name__)
    if not good:
        sys.exit('Jellyfin refused that key. Nothing changed.')
    write(PATH, key + '\n')
    print('Saved. Reload the Videos page.')


if __name__ == '__main__':
    main()
