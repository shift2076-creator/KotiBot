#!/usr/bin/env python3
"""Let Paperless sign in through Pocket ID (https://id.kotibot.app). Local passwords keep working.

Asks for the client ID and secret of the Pocket ID client (the secret is not shown), writes them to an
env file only root can read, and adds that file and the address of Pocket ID to the paperless service.
Accounts are not created: connect each one from inside Paperless. Can be run again to change the values.

    sudo python3 add_paperless_sso.py /home/snx/pi-services/docker-compose.yml /srv/pi-server/config/paperless/sso.env
"""
import getpass
import json
import os
import shutil
import sys
import time

ENV_PATH = '/srv/pi-server/config/paperless/sso.env'
ENV_ITEM = ['    - path: ' + ENV_PATH, '      required: false']
HOST = 'id.kotibot.app:192.168.4.90'


def env_text(client_id, secret):
    for value in (client_id, secret):
        if not value or any(c.isspace() or c in '\'"\\' for c in value):
            raise SystemExit('The client ID or secret is empty or holds spaces or quotes. Nothing was changed.')
    app = {'provider_id': 'pocket-id', 'name': 'Pocket ID', 'client_id': client_id, 'secret': secret,
           'settings': {'server_url': 'https://id.kotibot.app', 'token_auth_method': 'client_secret_basic'}}
    providers = {'openid_connect': {'OAUTH_PKCE_ENABLED': True, 'APPS': [app]}}
    return ('PAPERLESS_APPS=allauth.socialaccount.providers.openid_connect\n'
            'PAPERLESS_SOCIALACCOUNT_ALLOW_SIGNUPS=false\n'
            "PAPERLESS_SOCIALACCOUNT_PROVIDERS='" + json.dumps(providers, separators=(',', ':')) + "'\n")


def add_to_service(text):
    lines = text.split('\n')
    if '  paperless:' not in lines:
        raise SystemExit('No paperless service found in the compose file. Nothing was changed.')
    start = lines.index('  paperless:') + 1
    end = start
    while end < len(lines) and (not lines[end].strip() or lines[end].startswith('   ')):
        end += 1
    block = lines[start:end]
    if ENV_ITEM[0] not in block:
        if '    env_file:' not in block:
            raise SystemExit('The paperless service has no env_file list. Nothing was changed.')
        at = block.index('    env_file:') + 1
        while at < len(block) and block[at].startswith(('    - ', '      ')):
            at += 1
        block[at:at] = ENV_ITEM
    if '    - ' + HOST not in block:
        if '    extra_hosts:' in block:
            block.insert(block.index('    extra_hosts:') + 1, '    - ' + HOST)
        else:
            at = block.index('    env_file:')
            block[at:at] = ['    extra_hosts:', '    - ' + HOST]
    lines[start:end] = block
    return '\n'.join(lines)


def write_private(path, text):
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w') as stream:
        os.fchmod(stream.fileno(), 0o600)
        stream.write(text)


def main(argv, ask=input, ask_secret=getpass.getpass):
    if len(argv) != 3:
        raise SystemExit(__doc__)
    compose, env = argv[1], argv[2]
    with open(compose) as stream:
        original = stream.read()
    changed = add_to_service(original)
    values = env_text(ask('Client ID: ').strip(), ask_secret('Client secret (hidden): ').strip())
    write_private(env, values)
    print(env + ': written')
    if changed == original:
        print(compose + ': already set up')
        return
    backup = compose + '.pre-paperless-sso-' + time.strftime('%Y%m%d-%H%M%S')
    shutil.copy2(compose, backup)
    with open(compose, 'w') as stream:
        stream.write(changed)
    print(compose + ': updated (backup ' + backup + ')')


if __name__ == '__main__':
    main(sys.argv)
