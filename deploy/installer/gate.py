"""Put KotiBot's Pocket ID gate in front of Music and Library on their own names (subsystems/security/app_gate.py).

Caddy asks KotiBot who is signed in and passes the app user name on, over a network of its own, under a
header name made up on this machine. The apps believe that name only from Caddy's address on that network.
Phone apps (/music/rest) and the apps' password pages work as before.
"""
import copy
import secrets
import sqlite3
import time
from urllib import error as urlerror
from urllib import request as urlrequest

from configuration import APPS_BEGIN, GATE_BEGIN, GATE_END, remove_site_blocks, replace_managed, site_blocks

NETWORK = 'kotibot-gate'
SUBNET = '172.31.250.0/28'
# Docker hands out addresses from here only, so another app can never take Caddy's fixed one.
DYNAMIC = '172.31.250.8/29'
CADDY_IP = '172.31.250.2'
PREFIX = 'X-Gate-'
MUSIC = 'music.kotibot.lan'
LIBRARY = 'library.kotibot.lan'
KOTIBOT = '172.18.0.1:5000'
# Lines a hand-made or installer-made site for these names may hold. Anything else is someone's own change.
PLAIN = {
    MUSIC: {'tls internal', 'encode zstd gzip', 'redir / /music/ 302', 'reverse_proxy http://navidrome:4533'},
    LIBRARY: {'tls internal', 'encode zstd gzip', 'reverse_proxy calibre-web:8083'},
}


class GateError(Exception):
    pass


def environment(service):
    """A service's environment as a dict, whichever way the compose file wrote it."""
    value = service.get('environment') or {}
    if isinstance(value, list):
        value = dict(item.split('=', 1) if '=' in item else (item, None) for item in value)
    return dict(value)


def header_name(document):
    """The name already in use here, or a new one."""
    found = str(environment(document['services']['navidrome']).get('ND_EXTAUTH_USERHEADER') or '')
    return found if found.startswith(PREFIX) else PREFIX + secrets.token_hex(16)


def compose_gate(document, caddy_name, header):
    result = copy.deepcopy(document)
    services = result.get('services') or {}
    missing = [name for name in (caddy_name, 'navidrome', 'calibre-web', 'kotibot') if name not in services]
    if missing:
        raise GateError('The compose file has no ' + ', '.join(missing) + ' service.')
    for name, alias in ((caddy_name, None), ('navidrome', 'navidrome-gate'), ('calibre-web', 'calibre-gate')):
        service = services[name]
        if 'network_mode' in service:
            raise GateError(name + ' uses network_mode, so it cannot join a network.')
        networks = service.get('networks') or ['default']
        if isinstance(networks, list):
            networks = {item: None for item in networks}
        networks[NETWORK] = {'aliases': [alias]} if alias else {'ipv4_address': CADDY_IP}
        service['networks'] = networks
    result.setdefault('networks', {})
    result['networks'].setdefault('default', None)
    result['networks'][NETWORK] = {'internal': True, 'ipam': {'config': [{'subnet': SUBNET, 'ip_range': DYNAMIC}]}}
    music = environment(services['navidrome'])
    current = str(music.get('ND_EXTAUTH_USERHEADER') or '')
    if (current and not current.startswith(PREFIX)) or music.get('ND_REVERSEPROXYWHITELIST'):
        raise GateError('Navidrome already trusts a sign-in header set up some other way.')
    music.update({'ND_EXTAUTH_TRUSTEDSOURCES': CADDY_IP + '/32', 'ND_EXTAUTH_USERHEADER': header})
    services['navidrome']['environment'] = music
    kotibot = environment(services['kotibot'])
    hosts = [item for item in str(kotibot.get('KOTIBOT_TRUSTED_HOSTS') or '').split(',') if item]
    kotibot['KOTIBOT_TRUSTED_HOSTS'] = ','.join(hosts + [name for name in (MUSIC, LIBRARY) if name not in hosts])
    services['kotibot']['environment'] = kotibot
    return result


def _site(host, app, header, *, before='', passthrough='', upstream):
    return (f'https://{host} {{\n'
            '    tls internal\n'
            '    encode zstd gzip\n'
            f'{before}'
            f'    request_header -{header}\n'
            f'    handle /auth/gate/{app}/* {{\n        reverse_proxy {KOTIBOT}\n    }}\n'
            f'{passthrough}'
            '    handle {\n'
            f'        forward_auth {KOTIBOT} {{\n'
            f'            uri /auth/gate/{app}/check\n'
            f'            copy_headers X-Gate-User>{header}\n'
            '        }\n'
            f'        reverse_proxy {upstream}\n'
            '    }\n'
            '}\n')


def caddy_gate(text, header):
    """The Caddyfile with the two names moved into the gate's own block."""
    clean = replace_managed(text, GATE_BEGIN, GATE_END)
    if APPS_BEGIN not in clean:
        raise GateError('The app sites block is missing from the Caddyfile.')
    clean = clean.replace(f', https://{LIBRARY} {{', ' {')
    for block in site_blocks(clean):
        for host, plain in PLAIN.items():
            if any(name.split('//')[-1] == host for name in block['names']):
                lines = {line.strip() for line in block['body'].split('\n')
                         if line.strip() and not line.strip().startswith('#')}
                if block['names'] != [f'https://{host}'] or not lines <= plain:
                    raise GateError(f'The {host} site has changes of its own, so it was left alone.')
    clean = remove_site_blocks(clean, set(), (MUSIC, LIBRARY))
    music = _site(MUSIC, 'music', header, before='    redir / /music/ 302\n',
                  passthrough='    @phones path /music/rest/*\n'
                              '    handle @phones {\n        reverse_proxy navidrome:4533\n    }\n',
                  upstream='navidrome-gate:4533')
    library = _site(LIBRARY, 'library', header, upstream='calibre-gate:8083')
    return clean.rstrip('\n') + f'\n\n{GATE_BEGIN}\n{music}\n{library}{GATE_END}\n'


def calibre_settings(path, header):
    """Turn on Calibre-Web's header sign-in, from Caddy only. It must not be running."""
    database = sqlite3.connect(path)
    try:
        with database:
            row = database.execute('SELECT config_allow_reverse_proxy_header_login, '
                                   'config_reverse_proxy_login_header_name FROM settings').fetchone()
            if not row:
                raise GateError('Calibre-Web has no settings yet.')
            if row[0] and not str(row[1] or '').startswith(PREFIX):
                raise GateError('Calibre-Web already signs in from a header set up some other way.')
            database.execute('UPDATE settings SET config_allow_reverse_proxy_header_login=1, '
                             'config_reverse_proxy_login_header_name=?, config_reverse_proxy_trusted_ips=?, '
                             'config_reverse_proxy_use_shared_secret=0', (header, CADDY_IP))
    except sqlite3.Error:
        raise GateError('Calibre-Web settings could not be changed.') from None
    finally:
        database.close()


def probe(url='http://' + KOTIBOT + '/auth/gate/music/check', attempts=40, pause=3):
    """KotiBot must answer for the new name before Caddy is told to ask it."""
    opener = urlrequest.build_opener(urlrequest.ProxyHandler({}))
    for _ in range(attempts):
        try:
            with opener.open(urlrequest.Request(url, headers={'Host': MUSIC}), timeout=5) as response:
                if response.status == 204:
                    return
        except (urlerror.URLError, OSError):
            pass
        time.sleep(pause)
    raise GateError('KotiBot does not answer the gate check. Deploy the KotiBot image first.')


def install(*, compose, caddyfile, calibre_db, caddy_name, parse, dump, validate, write, up, stop, reload, check, say,
            clear):
    """Turn the gate on. Any failure puts the three files back and restarts what was restarted."""
    document = parse(compose.read_text())
    header = header_name(document)
    new_compose = dump(compose_gate(document, caddy_name, header))
    new_caddy = caddy_gate(caddyfile.read_text(), header)
    validate(new_caddy)
    before = {path: path.read_bytes() for path in (compose, caddyfile, calibre_db)}
    touched = []

    def restart(name):
        touched.append(name)
        up(name)

    def set_calibre():
        stop('calibre-web')
        touched.append('calibre-web')
        calibre_settings(calibre_db, header)
        up('calibre-web')

    # A failed run leaves its network behind, and Compose keeps using it with the old addresses.
    if NETWORK not in (document.get('networks') or {}):
        clear()

    try:
        write(compose, new_compose)
        restart('kotibot')
        check()
        restart('navidrome')
        set_calibre()
        write(caddyfile, new_caddy)
        restart(caddy_name)
        # "up" leaves a running Caddy alone when only its Caddyfile changed.
        reload()
    except BaseException:
        if 'calibre-web' in touched:
            stop('calibre-web')
        for path, content in before.items():
            # The database is only put back when it was stopped and changed here.
            if path != calibre_db or 'calibre-web' in touched:
                write(path, content)
        for name in dict.fromkeys(touched):
            up(name)
        if caddy_name in touched:
            reload()
        raise
    say('Music and Library now sign in with Pocket ID on music.kotibot.lan and library.kotibot.lan.')
