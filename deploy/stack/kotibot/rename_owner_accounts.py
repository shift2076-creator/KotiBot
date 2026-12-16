#!/usr/bin/env python3
"""Give the owner's accounts one name (`admin`) and tidy the connect account, in one run.

Run on the Pi, from the repository checkout. The first run only shows the plan:

    sudo python3 deploy/stack/kotibot/rename_owner_accounts.py
    sudo python3 deploy/stack/kotibot/rename_owner_accounts.py --apply

What it changes (each only if it is still as the plan shows; a step already done is skipped):

  Jukebox   user `serialnumberx@proton.me` becomes `admin`, email matthewjung@protonmail.com
  Library   `kotibot-connect` email becomes kotibot-connect@kotibot.invalid (Calibre-Web allows one account per email)
  Arcade    user `shift2076` becomes `admin`
  Photos    user `snx` becomes `admin`
  KotiBot   your own saved Jukebox and Arcade user names follow; native.json names the Jukebox connect account

--apply first copies each database to a backup folder, stops Jukebox, Library and Arcade for a moment, edits
their databases, and starts them again. Passwords, ids and data are never touched. Nothing secret is printed.
"""
import glob
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time

NATIVE = '/srv/pi-server/config/users/native.json'
SIGN_INS = '/srv/disk1/kotibot/data/protected/app_sign_ins/accounts.json'
BACKUPS = '/srv/disk1/kotibot/rename-backups-'
OWNER = 1000

EMAIL = 'matthewjung@protonmail.com'
CONNECT = 'kotibot-connect'
CONNECT_EMAIL = 'kotibot-connect@kotibot.invalid'

# (label, container, database, table, column, old value, new value, other columns to set)
SQLITE = [
    ('Jukebox', 'navidrome', '/srv/pi-server/config/navidrome/navidrome.db', 'user', 'user_name',
     'serialnumberx@proton.me', 'admin', {'email': EMAIL}),
    ('Library', 'calibre-web', '/srv/pi-server/config/calibre-web/app.db', 'user', 'name',
     CONNECT, CONNECT, {'email': CONNECT_EMAIL}),
    ('Arcade', 'arcade', '/srv/disk1/Server/Atari5200/retroassembly.sqlite', 'users', 'username',
     'shift2076', 'admin', {}),
]


def change(path, table, column, old, new, extra, apply):
    """'done', 'ready', 'missing', 'ambiguous' or 'taken'; with apply the row is updated when it is 'ready'."""
    con = sqlite3.connect(path)
    try:
        names = [row[0] for row in con.execute(f'select "{column}" from "{table}"')]
        count = names.count(old)
        if old == new:
            current = con.execute(f'select {",".join(f"{k}" for k in extra)} from "{table}" where "{column}"=?',
                                  (old,)).fetchone() if extra else ()
            if count != 1:
                return 'missing' if count == 0 else 'ambiguous'
            if extra and list(current) == list(extra.values()):
                return 'done'
        elif count == 0:
            return 'done' if new.casefold() in (n.casefold() for n in names) else 'missing'
        elif count > 1:
            return 'ambiguous'
        elif new.casefold() in (n.casefold() for n in names):
            return 'taken'
        if apply:
            sets = ', '.join([f'"{column}"=?'] + [f'"{k}"=?' for k in extra])
            with con:
                con.execute(f'update "{table}" set {sets} where "{column}"=?', (new, *extra.values(), old))
        return 'ready'
    finally:
        con.close()


def rename_own(text, old, new, credential):
    """The sign-in file text with this credential's own user names changed from old to new, and how many."""
    data = json.loads(text)
    count = 0
    for entry in (data.get(credential) or {}).values():
        if isinstance(entry, dict) and entry.get('username') == old:
            entry['username'] = new
            count += 1
    return json.dumps(data), count


def backup(paths, folder):
    os.makedirs(folder, mode=0o700, exist_ok=True)
    for path in paths:
        for source in glob.glob(path + '*'):
            shutil.copy2(source, os.path.join(folder, os.path.basename(os.path.dirname(source)) + '-' + os.path.basename(source)))


def write(path, text):
    info = os.stat(path)
    handle, temporary = tempfile.mkstemp(dir=os.path.dirname(path), prefix='.rename-')
    try:
        with os.fdopen(handle, 'w', encoding='utf-8') as stream:
            stream.write(text)
        os.chmod(temporary, info.st_mode & 0o777)
        os.chown(temporary, info.st_uid, info.st_gid)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def run(*command, timeout=60, **options):
    return subprocess.run(command, capture_output=True, text=True, timeout=timeout, **options)


def photos(apply, folder):
    """Lychee keeps its users in MariaDB: `snx` becomes `admin`. 'done', 'ready' or 'missing'."""
    def sql(statement, dump=False):
        program = 'mariadb-dump' if dump else 'mariadb -N'
        tail = ' users' if dump else f' -e "{statement}"'
        return run('docker', 'exec', 'lychee-db', 'sh', '-c',
                   f'{program} -u"$MARIADB_USER" -p"$MARIADB_PASSWORD" "$MARIADB_DATABASE"{tail}', timeout=60)
    names = sql('select username from users').stdout.split()
    if 'snx' not in names:
        return 'done' if 'admin' in names else 'missing'
    if 'admin' in names:
        return 'taken'
    if apply:
        dump = sql('', dump=True)
        if dump.returncode != 0 or not dump.stdout:
            raise RuntimeError('Photos backup failed; nothing changed')
        os.makedirs(folder, mode=0o700, exist_ok=True)
        with open(os.path.join(folder, 'lychee-users.sql'), 'w') as stream:
            stream.write(dump.stdout)
        os.chmod(os.path.join(folder, 'lychee-users.sql'), 0o600)
        if sql("update users set username='admin' where username='snx' limit 1").returncode != 0:
            raise RuntimeError('Photos would not rename the account')
    return 'ready'


def main():
    apply = '--apply' in sys.argv[1:]
    if os.uname().nodename != 'kotibot':
        sys.exit('Not on the Pi: run ssh kotibot first.')
    folder = BACKUPS + time.strftime('%Y%m%d-%H%M')
    with open(NATIVE, encoding='utf-8') as stream:
        native = json.load(stream)
    with open(SIGN_INS, encoding='utf-8') as stream:
        sign_ins = stream.read()
    plan = {}
    for label, container, path, table, column, old, new, extra in SQLITE:
        plan[label] = change(path, table, column, old, new, extra, apply=False)
    plan['Photos'] = photos(False, folder)
    if native['navidrome'].get('admin_username') == CONNECT:
        plan['native.json'] = 'done'
    else:
        con = sqlite3.connect('file:' + SQLITE[0][2] + '?mode=ro', uri=True)
        found = con.execute('select count(*) from user where user_name=?', (CONNECT,)).fetchone()[0]
        con.close()
        # native.json may only name the account once Jukebox has it, or KotiBot could not sign in.
        plan['native.json'] = 'ready' if found == 1 else 'missing'
    for label, state in plan.items():
        print(f'{label:11} {state}')
    blocked = [label for label, state in plan.items() if state in ('missing', 'ambiguous', 'taken')]
    if blocked:
        sys.exit('Stopped, nothing changed. Check: ' + ', '.join(blocked))
    if not apply:
        print('Dry run only. Run again with --apply to make the changes.')
        return
    stopped = []
    try:
        for label, container, path, *_ in SQLITE:
            if plan[label] == 'ready':
                run('docker', 'stop', container, timeout=90)
                stopped.append(container)
        backup([row[2] for row in SQLITE] + [NATIVE, SIGN_INS], folder)
        for label, container, path, table, column, old, new, extra in SQLITE:
            if plan[label] == 'ready':
                print(label, change(path, table, column, old, new, extra, apply=True))
        if plan['Photos'] == 'ready':
            print('Photos', photos(True, folder))
    finally:
        for container in stopped:
            run('docker', 'start', container, timeout=90)
    text, jukebox = rename_own(sign_ins, 'serialnumberx@proton.me', 'admin', 'jukebox-accounts')
    text, arcade = rename_own(text, 'shift2076', 'admin', 'arcade-accounts')
    if jukebox or arcade:
        write(SIGN_INS, text)
        print(f'KotiBot sign-ins: Jukebox {jukebox}, Arcade {arcade} updated')
    if plan['native.json'] == 'ready':
        native['navidrome']['admin_username'] = CONNECT
        write(NATIVE, json.dumps(native, indent=2) + '\n')
        print('native.json: Jukebox connect account updated')
    print('Backups in', folder)
    print('Done. Restart KotiBot to read native.json:  sudo docker restart kotibot')


if __name__ == '__main__':
    main()
