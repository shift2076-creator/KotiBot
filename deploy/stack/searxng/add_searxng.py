#!/usr/bin/env python3
"""Add SearXNG (https://search.kotibot.lan) to the live compose file and Caddyfile.

Adds only what is missing and can be run again safely. A file that changes is first copied beside itself.
SearXNG writes its own settings.yml, with a random secret key, into its config folder on first start.

    sudo python3 add_searxng.py /home/snx/pi-services/docker-compose.yml /srv/pi-server/config/caddy/Caddyfile
"""
import shutil
import sys
import time

NAME = 'search.kotibot.lan'
SERVICE = """  searxng:
    image: ghcr.io/searxng/searxng:2026.10.25-54ca1d9cf
    container_name: searxng
    restart: unless-stopped
    environment:
      SEARXNG_BASE_URL: https://search.kotibot.lan/
    volumes:
    - /srv/pi-server/config/searxng:/etc/searxng
    - /srv/pi-server/config/searxng-cache:/var/cache/searxng
    security_opt:
    - no-new-privileges:true
    logging:
      driver: json-file
      options:
        max-size: 1m
        max-file: '1'
"""
SITE = """https://search.kotibot.lan {
    tls internal
    encode zstd gzip
    reverse_proxy searxng:8080
}
"""


def add_service(text):
    lines = text.split('\n')
    if '  searxng:' in (line.rstrip() for line in lines):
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
        print(path + ': already has SearXNG')
        return
    backup = path + '.pre-searxng-' + time.strftime('%Y%m%d-%H%M%S')
    shutil.copy2(path, backup)
    # Written in place: the Caddy container has this very file mounted.
    with open(path, 'w') as stream:
        stream.write(changed)
    print(path + ': SearXNG added (backup ' + backup + ')')


def main(argv):
    if len(argv) != 3:
        raise SystemExit(__doc__)
    apply(argv[1], add_service)
    apply(argv[2], add_site)


if __name__ == '__main__':
    main(sys.argv)
