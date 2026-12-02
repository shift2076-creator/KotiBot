#!/usr/bin/env python3
"""Drop the old pivault- prefix from container names in the live Compose file and Caddyfile.

Usage: rename_containers.py <docker-compose.yml> <Caddyfile>

Container names become the service names (portal: kotibot-users, Caddy: caddy). Only names are
edited: image names, labels and everything else stay as they are. Running it twice changes nothing.
"""
import re
import sys

# Container names that simply lose the prefix.
PLAIN = ('arcade', 'kiwix', 'paperless-db', 'paperless-broker', 'paperless', 'vaultwarden')
CONTAINERS = {'pivault-' + name: name for name in PLAIN}
CONTAINERS.update({'pivault-https': 'caddy', 'pivault-users': 'kotibot-users'})
# Compose service keys that change with them.
SERVICES = {'vault-https': 'caddy', 'pivault-users': 'kotibot-users'}
# Names Caddy dials (the container or service name).
UPSTREAMS = dict(CONTAINERS)


def update_compose(text):
    lines = []
    for line in text.split('\n'):
        key = re.fullmatch(r'  ([A-Za-z0-9_.-]+):', line)
        if key and key.group(1) in SERVICES:
            line = '  ' + SERVICES[key.group(1)] + ':'
        name = re.fullmatch(r'(\s+container_name:\s+)(\S+)', line)
        if name and name.group(2) in CONTAINERS:
            line = name.group(1) + CONTAINERS[name.group(2)]
        item = re.fullmatch(r'(\s+-\s+)(\S+)', line)
        if item and item.group(2) in SERVICES:
            line = item.group(1) + SERVICES[item.group(2)]
        lines.append(line)
    return '\n'.join(lines)


def update_caddyfile(text):
    pattern = re.compile(r'(reverse_proxy\s+)(' + '|'.join(re.escape(name) for name in UPSTREAMS) + r')(?=[:\s])')
    return pattern.sub(lambda match: match.group(1) + UPSTREAMS[match.group(2)], text)


def leftovers(compose_text, caddy_text):
    """Lines that still mention an old name, for the owner to look at (images are fine)."""
    found = []
    old = re.compile('|'.join(re.escape(name) for name in list(CONTAINERS) + list(SERVICES)))
    for label, text in (('compose', compose_text), ('Caddyfile', caddy_text)):
        for number, line in enumerate(text.split('\n'), 1):
            if line.lstrip().startswith('image:'):
                continue
            if old.search(line):
                found.append('%s:%d: %s' % (label, number, line.strip()))
    return found


def main(argv):
    if len(argv) != 3:
        raise SystemExit(__doc__)
    compose_path, caddy_path = argv[1], argv[2]
    compose = open(compose_path).read()
    caddy = open(caddy_path).read()
    new_compose = update_compose(compose)
    new_caddy = update_caddyfile(caddy)
    if new_compose != compose:
        open(compose_path, 'w').write(new_compose)
    if new_caddy != caddy:
        open(caddy_path, 'w').write(new_caddy)
    print('compose: %s' % ('renamed' if new_compose != compose else 'already done'))
    print('Caddyfile: %s' % ('renamed' if new_caddy != caddy else 'already done'))
    for line in leftovers(new_compose, new_caddy):
        print('CHECK (still mentions an old name): ' + line)


if __name__ == '__main__':
    main(sys.argv)
