#!/usr/bin/env python3
"""Add Syncthing to the live compose file, for the Videos page's Sync to folder.

Adds only what is missing and can be run again safely. A file that changes is first copied beside itself.
Creates the config folder and, once, a random API key. The key goes in two root-or-owner-only files and is never
printed: the container's env file, and KotiBot's credentials folder (read-only inside KotiBot) as syncthing-api-key.
The web page and API answer only on the Compose bridge gateway (172.18.0.1:8384), never on the LAN.
Port 22000 (TCP and UDP) is the sync port other computers connect to; a device must be accepted before it can sync.

    sudo python3 add_syncthing.py /home/snx/pi-services/docker-compose.yml /srv/pi-server/config/syncthing /srv/disk1/kotibot/credentials
"""
import os
import secrets
import shutil
import sys
import time

SERVICE = """  syncthing:
    image: syncthing/syncthing:2.1.7
    container_name: syncthing
    hostname: kotibot-syncthing
    restart: unless-stopped
    user: 1000:1000
    env_file:
    - /srv/pi-server/config/syncthing/syncthing.env
    environment:
      STNOUPGRADE: 'true'
    ports:
    - 172.18.0.1:8384:8384
    - 22000:22000/tcp
    - 22000:22000/udp
    volumes:
    - /srv/pi-server/config/syncthing:/var/syncthing/config
    - /srv/disk3/videos:/folders/videos
    - /srv/disk3/video-folders:/folders/video-folders
    cap_drop:
    - ALL
    security_opt:
    - no-new-privileges:true
    logging:
      driver: json-file
      options:
        max-size: 1m
        max-file: '1'
"""


def add_service(text):
    lines = text.split('\n')
    if '  syncthing:' in (line.rstrip() for line in lines):
        return text
    if 'services:' not in lines:
        raise SystemExit('No services section found in the compose file.')
    at = lines.index('services:') + 1
    lines[at:at] = SERVICE.rstrip('\n').split('\n')
    return '\n'.join(lines)


def apply(path, change):
    with open(path) as stream:
        original = stream.read()
    changed = change(original)
    if changed == original:
        print(path + ': already has Syncthing')
        return
    backup = path + '.pre-syncthing-' + time.strftime('%Y%m%d-%H%M%S')
    shutil.copy2(path, backup)
    with open(path, 'w') as stream:
        stream.write(changed)
    print(path + ': Syncthing added (backup ' + backup + ')')


def write_private(path, text, owner=None):
    """Create a file only the owner can read; an existing file is never replaced."""
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'w') as stream:
        stream.write(text)
    if owner is not None and os.geteuid() == 0:
        os.chown(path, owner, owner)
    print(path + ': created')


def prepare(folder, credentials, owner=1000):
    """The config folder the container user can write, and the API key, which is never replaced or printed."""
    os.makedirs(folder, mode=0o700, exist_ok=True)
    if os.geteuid() == 0:
        os.chown(folder, owner, owner)
    env = os.path.join(folder, 'syncthing.env')
    shared = os.path.join(credentials, 'syncthing-api-key')
    have_env, have_shared = os.path.exists(env), os.path.exists(shared)
    if have_env and have_shared:
        print(env + ': kept')
        print(shared + ': kept')
        return
    if have_env != have_shared:
        raise SystemExit('Only one of the two key files exists; remove it and run again so both hold the same key.')
    key = secrets.token_urlsafe(32)
    write_private(env, 'STGUIAPIKEY=' + key + '\n')
    write_private(shared, key + '\n', owner)


def main(argv):
    if len(argv) != 4:
        raise SystemExit(__doc__)
    prepare(argv[2], argv[3])
    apply(argv[1], add_service)


if __name__ == '__main__':
    main(sys.argv)
