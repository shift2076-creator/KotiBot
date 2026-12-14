#!/usr/bin/env python3
"""The Pi side of KotiBot's Services page: switch a service on or off, rename it or move its port.

KotiBot cannot touch Docker or Caddy. It leaves one request in the Jobs folder; ``kotibot-services.path``
starts this script as root, which accepts only the services and operations listed here, then publishes what
happened. The installer imports this file too, so a rename or a new port survives the next install.
"""
import argparse
import json
import os
from pathlib import Path
import re
import socket
import ssl
import stat
import subprocess
import tempfile
import time

PI_ADDRESS = '192.168.4.90'
DOMAIN = 'kotibot.lan'
REQUEST = '.state/services.request'
STATUS = '.runs/services.json'
CADDY = 'caddy'
OPERATIONS = ('status', 'on', 'off', 'edit')


def _service(name, container, sub, port=None, editable=False):
    return {'name': name, 'container': container, 'sub': sub, 'port': port, 'editable': editable}


# editable: nothing else depends on this service's address. The others are tied to a sign-in (Pocket ID
# callbacks, the app gate, passkeys), so a rename would break it.
SERVICES = {
    'arcade': _service('Arcade', 'arcade', 'arcade', 8000, True),
    'documents': _service('Documents', 'paperless', 'paperless', 8085),
    'jukebox': _service('Jukebox', 'navidrome', 'music'),
    'library': _service('Library', 'calibre-web', 'library', 8083),
    'passwords': _service('Passwords', 'vaultwarden', 'vault', 8448),
    'photos': _service('Photos', 'lychee', 'photos', 8446),
    'search': _service('Search', 'searxng', 'search', None, True),
    'theater': _service('Theater', 'jellyfin', 'jellyfin', 8096, True),
    'wiki': _service('Wiki', 'kiwix', 'wiki', 8084, True),
}
NAME = re.compile(r'[a-z0-9](?:[a-z0-9-]{0,30}[a-z0-9])?')
RESERVED_NAMES = {'www', 'id', 'kotibot'}
# Ports something else on the Pi already answers on.
RESERVED_PORTS = {5000, 5232, 8001, 8002, 8004, 8010, 8447, 8449, 4533}


class Refused(Exception):
    """The request cannot be done; the message is a short code KotiBot shows in words."""


def current(overrides, key):
    """(sub, port) this service answers on now."""
    chosen = overrides.get(key) or {}
    service = SERVICES[key]
    return chosen.get('name') or service['sub'], chosen.get('port') or service['port']


def validate_edit(overrides, key, name, port):
    """The clean (name, port) for an edit, or Refused."""
    service = SERVICES.get(key)
    if not service:
        raise Refused('unknown_service')
    if not service['editable']:
        raise Refused('address_locked')
    name = str(name or '').strip().lower()
    others = [current(overrides, other) for other in SERVICES if other != key]
    if not NAME.fullmatch(name):
        raise Refused('bad_name')
    if name in RESERVED_NAMES or name in {sub for sub, _ in others}:
        raise Refused('name_taken')
    if service['port'] is None:
        return name, None
    text = str(port or '').strip()
    if not re.fullmatch(r'[0-9]{4,5}', text) or not 1024 <= int(text) <= 65535:
        raise Refused('bad_port')
    if int(text) in RESERVED_PORTS or int(text) in {taken for _, taken in others}:
        raise Refused('port_taken')
    return name, int(text)


def readdress(text, old, new):
    """The Caddyfile with one site address renamed. The address must appear exactly once."""
    changed, count = re.subn(re.escape(old) + r'(?=[\s,{])', lambda _: new, text)
    if count != 1:
        raise Refused('address_not_found')
    return changed


def change_caddyfile(text, old, new):
    (old_name, old_port), (name, port) = old, new
    if name != old_name:
        text = readdress(text, f'https://{old_name}.{DOMAIN}', f'https://{name}.{DOMAIN}')
    if port != old_port:
        text = readdress(text, f'https://{PI_ADDRESS}:{old_port}', f'https://{PI_ADDRESS}:{port}')
    return text


def apply_overrides(text, overrides):
    """For the installer: put the chosen names and ports back into a Caddyfile it has just rebuilt."""
    for key, service in SERVICES.items():
        chosen = current(overrides, key)
        default = service['sub'], service['port']
        # A site the Caddyfile does not have is left alone.
        if chosen != default and f'https://{default[0]}.{DOMAIN}' in text:
            text = change_caddyfile(text, default, chosen)
    return text


def change_compose(document, key, caddy_service, old, new):
    """Edit the Compose document in place for a move; returns the services to recreate."""
    (old_name, old_port), (name, port) = old, new
    recreate = []
    if port != old_port:
        ports = document['services'][caddy_service].get('ports') or []
        before = f'{PI_ADDRESS}:{old_port}:{old_port}'
        if ports.count(before) != 1:
            raise Refused('address_not_found')
        ports[ports.index(before)] = f'{PI_ADDRESS}:{port}:{port}'
        recreate.append(caddy_service)
    if key == 'search' and name != old_name:
        document['services']['searxng'].setdefault('environment', {})['SEARXNG_BASE_URL'] = \
            f'https://{name}.{DOMAIN}/'
        recreate.append('searxng')
    return recreate


def load(path):
    try:
        value = json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def publish_json(path, value):
    handle, temporary = tempfile.mkstemp(dir=Path(path).parent, prefix='.services-')
    try:
        with os.fdopen(handle, 'w', encoding='utf-8') as stream:
            json.dump(value, stream)
        os.chmod(temporary, 0o644)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def take_request(jobs):
    """Read and remove the waiting request. The folder is writable by KotiBot, so nothing in it is trusted."""
    path = Path(jobs) / REQUEST
    try:
        handle = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:
        handle = None
    try:
        if handle is None or not stat.S_ISREG(os.fstat(handle).st_mode):
            return None
        value = json.loads(os.read(handle, 4096))
    except ValueError:
        return None
    finally:
        if handle is not None:
            os.close(handle)
        if os.path.lexists(path) and not (path.is_dir() and not path.is_symlink()):
            os.unlink(path)
    return value if isinstance(value, dict) else None


def command(args, *, timeout=180):
    result = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
    if result.returncode:
        # Command output can name private settings; only the program and step are reported.
        raise OSError(' '.join(args[:2]) + ' failed')
    return result.stdout


def answers(name, port, *, attempts=30, pause=2, any_status=False):
    """True once Caddy serves this name with its own certificate and the app behind it replies."""
    context = ssl.create_default_context()
    context.check_hostname, context.verify_mode = False, ssl.CERT_NONE
    host = f'{name}.{DOMAIN}'
    for attempt in range(attempts):
        try:
            with socket.create_connection((PI_ADDRESS, port), timeout=10) as raw:
                with context.wrap_socket(raw, server_hostname=host) as stream:
                    stream.sendall(f'GET / HTTP/1.1\r\nHost: {host}\r\nConnection: close\r\n\r\n'.encode())
                    line = stream.recv(64).split()
                    if len(line) > 1 and (any_status or int(line[1]) < 500):
                        return True
        except (OSError, ValueError):
            pass
        time.sleep(pause)
    return False


class Host:
    def __init__(self, jobs, config, *, run=command, check=answers, parse=None, dump=None):
        self.jobs, self.config = Path(jobs), Path(config)
        self.run, self.check, self.parse, self.dump = run, check, parse, dump

    def states(self, overrides):
        listed = self.run(['docker', 'ps', '--all', '--format', '{{.Names}} {{.State}}'])
        found = dict(line.split(' ', 1) for line in listed.splitlines() if ' ' in line)
        rows = {}
        for key, service in SERVICES.items():
            state = found.get(service['container'])
            if state is None:
                continue
            name, port = current(overrides, key)
            state = 'on' if state == 'running' else 'off' if (overrides.get(key) or {}).get('off') else 'down'
            rows[key] = {'state': state, 'name': name, 'port': port}
        return rows

    def publish(self, **result):
        publish_json(self.jobs / STATUS, {**result, 'services': self.states(load(self.config))})

    def switch(self, key, on):
        overrides = load(self.config)
        container = SERVICES[key]['container']
        self.run(['docker', 'start' if on else 'stop', container])
        chosen = dict(overrides.get(key) or {})
        chosen.pop('off', None)
        if not on:
            chosen['off'] = True
        publish_json(self.config, {**overrides, key: chosen})

    def caddy(self):
        """(Caddyfile, compose command, Compose file, Caddy's service name) from the running container."""
        found = json.loads(self.run(['docker', 'inspect', CADDY]))[0]
        labels = found['Config']['Labels']
        folder = Path(labels['com.docker.compose.project.working_dir'])
        compose = folder / labels['com.docker.compose.project.config_files'].split(',')[0]
        caddyfile = next(Path(item['Source']) for item in found['Mounts']
                         if item['Destination'] == '/etc/caddy/Caddyfile')
        line = ['docker', 'compose', '--project-directory', str(folder),
                '-p', labels['com.docker.compose.project'], '-f', str(compose)]
        return caddyfile, line, compose, labels['com.docker.compose.service']

    def edit(self, key, name, port):
        overrides = load(self.config)
        new = validate_edit(overrides, key, name, port)
        old = current(overrides, key)
        if new == old:
            return
        if self.parse is None:
            import yaml  # Only the Pi needs it; KotiBot imports this file for the service list.
            self.parse, self.dump = yaml.safe_load, lambda value: yaml.safe_dump(value, sort_keys=False)
        caddyfile, compose, compose_file, caddy_service = self.caddy()
        caddy_before, compose_before = caddyfile.read_text(), compose_file.read_text()
        caddy_after = change_caddyfile(caddy_before, old, new)
        document = self.parse(compose_before)
        recreate = change_compose(document, key, caddy_service, old, new)
        self.validate(caddy_after)

        def apply(services):
            for service in services:
                # A service that is off stays off; it picks the change up when it is next started.
                if service != caddy_service and (overrides.get(key) or {}).get('off'):
                    self.run(compose + ['up', '--no-start', '--no-deps', service])
                else:
                    self.run(compose + ['up', '-d', '--no-deps', service], timeout=300)
            if caddy_service not in services:
                self.run(['docker', 'exec', CADDY, 'caddy', 'reload', '--config', '/etc/caddy/Caddyfile',
                          '--adapter', 'caddyfile'])

        try:
            # Written in place: Caddy mounts this one file, so a replaced file would not be seen.
            caddyfile.write_text(caddy_after)
            if recreate:
                compose_file.write_text(self.dump(document))
            apply(recreate)
            off = (overrides.get(key) or {}).get('off', False)
            if not self.check(new[0], new[1] or 443, any_status=off):
                raise Refused('new_address_silent')
        except BaseException:
            caddyfile.write_text(caddy_before)
            compose_file.write_text(compose_before)
            apply(recreate)
            raise
        publish_json(self.config, {**overrides, key: {**(overrides.get(key) or {}), 'name': new[0],
                                                      **({'port': new[1]} if new[1] else {})}})

    def validate(self, text):
        remote = '/tmp/kotibot-services.caddy'
        with tempfile.TemporaryDirectory() as folder:
            candidate = Path(folder, 'Caddyfile')
            candidate.write_text(text)
            self.run(['docker', 'cp', str(candidate), CADDY + ':' + remote])
        try:
            self.run(['docker', 'exec', CADDY, 'caddy', 'validate', '--config', remote, '--adapter', 'caddyfile'])
        finally:
            self.run(['docker', 'exec', CADDY, 'rm', '-f', remote])

    def handle(self):
        request = take_request(self.jobs)
        if request is None:
            return self.publish()
        done = str(request.get('id') or '')[:64]
        operation, key = request.get('op'), request.get('service')
        error = ''
        try:
            if operation not in OPERATIONS or (operation != 'status' and key not in SERVICES):
                raise Refused('unknown_request')
            if operation != 'status':
                self.publish(busy=done)
            if operation in ('on', 'off'):
                self.switch(key, operation == 'on')
            elif operation == 'edit':
                self.edit(key, request.get('name'), request.get('port'))
        except Refused as refused:
            error = str(refused)
        except Exception:
            error = 'failed'
        self.publish(done=done, ok=not error, error=error)


def main(arguments=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--jobs', required=True)
    parser.add_argument('--config', required=True)
    options = parser.parse_args(arguments)
    Host(options.jobs, options.config).handle()


if __name__ == '__main__':
    main()
