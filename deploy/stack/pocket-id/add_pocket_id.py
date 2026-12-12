#!/usr/bin/env python3
"""Add Pocket ID (https://id.kotibot.app) to the live compose file and Caddyfile.

Adds only what is missing and can be run again safely. A file that changes is first copied beside itself.
Creates the data folders and, once, an env file holding a random encryption key (root only, never printed).
The certificate is obtained by DNS-01, so Caddy must be the image from deploy/stack/caddy.

    sudo python3 add_pocket_id.py /home/snx/pi-services/docker-compose.yml /srv/pi-server/config/caddy/Caddyfile /srv/pi-server/config/pocket-id
"""
import base64
import os
import secrets
import shutil
import sys
import time

NAME = 'id.kotibot.app'
SERVICE = """  pocket-id:
    image: ghcr.io/pocket-id/pocket-id:v3.0.0
    container_name: pocket-id
    restart: unless-stopped
    user: 1000:1000
    env_file:
    - /srv/pi-server/config/pocket-id/pocket-id.env
    environment:
      APP_URL: https://id.kotibot.app
      TRUST_PROXY: 172.18.0.0/16
      ANALYTICS_DISABLED: 'true'
    volumes:
    - /srv/pi-server/config/pocket-id/data:/app/data
    - /srv/pi-server/config/pocket-id/cache:/app/cache
    healthcheck:
      test: [CMD, /app/pocket-id, healthcheck]
      interval: 1m30s
      timeout: 5s
      retries: 2
      start_period: 10s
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
SITE = """https://id.kotibot.app {
    tls {
        dns cloudflare {env.CF_API_TOKEN}
        resolvers 1.1.1.1
    }
    encode zstd gzip
    reverse_proxy pocket-id:1411
}
"""


def add_service(text):
    lines = text.split('\n')
    if '  pocket-id:' in (line.rstrip() for line in lines):
        return text
    if 'services:' not in lines:
        raise SystemExit('No services section found in the compose file.')
    at = lines.index('services:') + 1
    lines[at:at] = SERVICE.rstrip('\n').split('\n')
    return '\n'.join(lines)


def add_site(text):
    if NAME in text:
        return text
    return text.rstrip('\n') + '\n\n' + SITE


def apply(path, change):
    with open(path) as stream:
        original = stream.read()
    changed = change(original)
    if changed == original:
        print(path + ': already has Pocket ID')
        return
    backup = path + '.pre-pocket-id-' + time.strftime('%Y%m%d-%H%M%S')
    shutil.copy2(path, backup)
    # Written in place: the Caddy container has this very file mounted.
    with open(path, 'w') as stream:
        stream.write(changed)
    print(path + ': Pocket ID added (backup ' + backup + ')')


def prepare(folder, owner=1000):
    """Folders the container user can write, and the encryption key, which is never replaced."""
    os.makedirs(folder, mode=0o700, exist_ok=True)
    for name in ('data', 'cache'):
        path = os.path.join(folder, name)
        os.makedirs(path, mode=0o700, exist_ok=True)
        if os.geteuid() == 0:
            os.chown(path, owner, owner)
    env = os.path.join(folder, 'pocket-id.env')
    if os.path.exists(env):
        print(env + ': kept')
        return
    key = base64.b64encode(secrets.token_bytes(32)).decode()
    with os.fdopen(os.open(env, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'w') as stream:
        stream.write('ENCRYPTION_KEY=' + key + '\n')
    print(env + ': created')


def main(argv):
    if len(argv) != 4:
        raise SystemExit(__doc__)
    prepare(argv[3])
    apply(argv[1], add_service)
    apply(argv[2], add_site)


if __name__ == '__main__':
    main(sys.argv)
