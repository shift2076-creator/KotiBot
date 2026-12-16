#!/usr/bin/env python3
"""Rename KotiBot's Jukebox (Navidrome) connect account to `kotibot-connect`.

Run on the Pi, from the repository checkout:

    sudo python3 deploy/stack/kotibot/rename_jukebox_connect.py

KotiBot signs in to Navidrome as an administrator whose name and password are in users/native.json
(`navidrome.admin_username`). This renames that account in Navidrome and writes the new name into
native.json, in that order. The password is read from native.json and never changed or printed. If the
renamed account cannot sign in with the same password, the old name is put back and native.json is left
alone. Restart KotiBot afterwards: it reads native.json when it starts.
"""
import json
import os
import sys
import tempfile
from urllib import parse as urlparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from set_family_accounts import JUKEBOX, NATIVE, call, rows  # noqa: E402

NEW_USER = 'kotibot-connect'
NEW_NAME = 'KotiBot connect'


def login(base, user, password, send):
    status, body = send('POST', base + '/auth/login', {'username': user, 'password': password})
    ok = status == 200 and isinstance(body, dict) and body.get('isAdmin') is True and body.get('token')
    return body['token'] if ok else None


def rename(native, send=call, base=JUKEBOX):
    """Rename the account in Navidrome. Returns the old name; raises RuntimeError and leaves things as they were."""
    music = native.get('navidrome') or {}
    old, password = music.get('admin_username'), music.get('admin_password')
    if not old or not password:
        raise RuntimeError('native.json has no Navidrome administrator login')
    if old == NEW_USER:
        return old
    token = login(base, old, password, send)
    if not token:
        raise RuntimeError('Navidrome did not accept the administrator login from native.json')
    admin = {'X-ND-Authorization': 'Bearer ' + token}
    _, users = send('GET', base + '/api/user', headers=admin)
    users = [row for row in rows(users) if isinstance(row, dict)]
    if any(str(row.get('userName', '')).casefold() == NEW_USER for row in users):
        raise RuntimeError(f'Navidrome already has an account named {NEW_USER}')
    mine = next((row for row in users if row.get('userName') == old), None)
    if not mine or not mine.get('id'):
        raise RuntimeError('Navidrome does not list that administrator')
    path = base + '/api/user/' + urlparse.quote(mine['id'], safe='')

    def put(name, display):
        status, _ = send('PUT', path, {'id': mine['id'], 'userName': name, 'name': display,
                                       'email': mine.get('email') or '', 'isAdmin': True}, headers=admin)
        return status == 200

    if not put(NEW_USER, NEW_NAME):
        raise RuntimeError('Navidrome would not rename the account; nothing changed')
    if not login(base, NEW_USER, password, send):
        put(old, mine.get('name') or old)
        raise RuntimeError('The renamed account would not sign in; the old name was put back')
    return old


def write_native(path, native):
    """Write native.json back with the same mode and owner, atomically."""
    info = os.stat(path)
    handle, temporary = tempfile.mkstemp(dir=os.path.dirname(path), prefix='.native-')
    try:
        with os.fdopen(handle, 'w', encoding='utf-8') as stream:
            json.dump(native, stream, indent=2)
            stream.write('\n')
        os.chmod(temporary, info.st_mode & 0o777)
        os.chown(temporary, info.st_uid, info.st_gid)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def main():
    with open(NATIVE, encoding='utf-8') as stream:
        native = json.load(stream)
    try:
        old = rename(native)
    except RuntimeError as problem:
        sys.exit(str(problem))
    if old == NEW_USER:
        sys.exit('Already named ' + NEW_USER + '. Nothing changed.')
    native['navidrome']['admin_username'] = NEW_USER
    write_native(NATIVE, native)
    print('Renamed the Jukebox connect account and native.json. Now restart KotiBot:')
    print('    sudo docker restart kotibot')


if __name__ == '__main__':
    main()
