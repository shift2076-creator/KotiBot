"""Install and manage approved apps on phones over Wi-Fi, from the KotiBot server.

Android's Wireless debugging is paired once per phone with a six-digit code. After
that adb on this server finds the phone on the LAN and Sync works from any browser.
The adb server listens only on a socket in KotiBot's private runtime folder (never
a TCP port), and its key is kept in the private admin folder: whoever holds that
key controls the paired phones.
"""

from __future__ import annotations

import base64
import hashlib
import io
import ipaddress
import secrets
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

from . import devices, store

CODE = re.compile(r'[0-9]{6}')
DEVICE_LINE = re.compile(r'^(.+?)\s+device$', re.M)
PAIRING_SERVICE = re.compile(r'_adb-tls-pairing\._tcp\.?\s+(\S+:\d+)')
VERSION_NAME = re.compile(r'versionName=(\S+)')
NEW_STATE = re.compile(r'new state: (\S+)')
FIND_SECONDS = 10
_LOCK = threading.Lock()


class SyncError(devices.DeviceError):
    """Something the person can fix. The message is shown as is."""


def _environment():
    home = store.root() / 'adb'
    home.mkdir(mode=0o700, parents=True, exist_ok=True)
    runtime = Path(os.environ.get('KOTIBOT_RUNTIME_DIR') or home)
    return {**os.environ, 'HOME': str(home),
            'ADB_SERVER_SOCKET': 'localfilesystem:%s' % (runtime / 'adb.sock'),
            'ADB_MDNS_OPENSCREEN': '1'}


def run(*args, timeout=60):
    """adb's output. It often exits 0 on failure, so callers read the text."""
    binary = shutil.which('adb')
    if not binary:
        raise SyncError('adb is not installed on the KotiBot server.')
    try:
        # Output goes to pipes, so the server is started first and does not hold them open.
        environment = _environment()
        subprocess.run([binary, 'start-server'], env=environment, stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30, check=False)
        result = subprocess.run([binary, *args], env=environment, stdin=subprocess.DEVNULL,
                                capture_output=True, text=True, timeout=timeout, check=False)
    except subprocess.TimeoutExpired:
        raise SyncError('The phone did not answer in time.')
    except OSError as error:
        raise SyncError('adb could not run: %s' % error)
    return result.stdout + result.stderr


def _wait(find):
    """mDNS answers take a few seconds; ask once a second until there is one."""
    for attempt in range(FIND_SECONDS):
        found = find()
        if found:
            return found
        if attempt + 1 < FIND_SECONDS:
            time.sleep(1)
    return None


def _address(value):
    """A private network IP and port, or SyncError."""
    host, _, port = str(value or '').strip().rpartition(':')
    try:
        ip = ipaddress.ip_address(host.strip('[]'))
        number = int(port)
    except ValueError:
        raise SyncError('Enter the address as shown on the phone, for example 192.168.4.20:37123.')
    if not ip.is_private or ip.is_loopback or not 1 <= number <= 65535:
        raise SyncError('That is not a phone address on your network.')
    return ('[%s]:%d' if ip.version == 6 else '%s:%d') % (ip, number)


def _serials():
    return DEVICE_LINE.findall(run('devices'))


def _connected():
    """{device id: serial} for every reachable phone, registering any new one."""
    phones = {}
    for serial in _wait(_serials) or []:
        android_id = run('-s', serial, 'shell', 'settings', 'get', 'secure', 'android_id').strip()
        if not devices.ANDROID_ID.fullmatch(android_id):
            continue
        phone = devices.identify({
            'android_id': android_id,
            'model': run('-s', serial, 'shell', 'getprop', 'ro.product.model').strip(),
            'android_release': run('-s', serial, 'shell', 'getprop', 'ro.build.version.release').strip(),
        })
        phones[phone['id']] = serial
    return phones


def pair(code, address='', connect_address=''):
    """Pair and register a phone. 'need' names the address to ask for when the network search finds none."""
    code = str(code or '').strip()
    if not _LOCK.acquire(blocking=False):
        raise SyncError('A sync is already running.')
    try:
        if code:
            if not CODE.fullmatch(code):
                raise SyncError('The pairing code is the six digits shown on the phone.')
            if address:
                target = _address(address)
            else:
                found = _wait(lambda: PAIRING_SERVICE.search(run('mdns', 'services')))
                if not found:
                    return {'paired': False, 'need': 'address'}
                target = found.group(1)
            if 'Successfully paired' not in run('pair', target, code):
                raise SyncError('Pairing failed. Check the code; the phone shows a new one each time.')
        elif not connect_address:
            raise SyncError('Enter the six-digit pairing code.')
        if connect_address:
            run('connect', _address(connect_address))
        count = len(_connected())
        return {'paired': True, 'need': '' if count else 'connect_address'}
    finally:
        _LOCK.release()


QR_MINUTES = 10
_QR = {}


def pair_qr_start():
    """A pairing QR for Wireless debugging > Pair device with QR code. Android shows the pairing service under the
    name in the QR and takes the password in it as the pairing code, so nobody types six digits."""
    import qrcode
    import qrcode.image.svg
    name = 'kotibot-' + secrets.token_hex(4)
    password = '%06d' % secrets.randbelow(1000000)
    _QR.clear()
    _QR.update({'name': name, 'password': password, 'until': time.monotonic() + QR_MINUTES * 60})
    stream = io.BytesIO()
    qrcode.make('WIFI:T:ADB;S:%s;P:%s;;' % (name, password), image_factory=qrcode.image.svg.SvgPathImage,
                box_size=6, border=4).save(stream)
    return {'qr': base64.b64encode(stream.getvalue()).decode(), 'minutes': QR_MINUTES}


def pair_qr_check():
    """Look once for the phone that scanned the QR. {'paired': False} until it is found; then pairs it."""
    if not _QR or time.monotonic() > _QR['until']:
        _QR.clear()
        raise SyncError('That QR code has expired. Make a new one.')
    if not _LOCK.acquire(blocking=False):
        raise SyncError('A sync is already running.')
    try:
        found = re.search(r'^%s\s+_adb-tls-pairing\._tcp\.?\s+(\S+:\d+)' % re.escape(_QR['name']),
                          run('mdns', 'services'), re.M)
        if not found:
            return {'paired': False}
        target = _address(found.group(1))
        if 'Successfully paired' not in run('pair', target, _QR['password']):
            raise SyncError('Pairing failed. Make a new QR code and scan it again.')
        _QR.clear()
        count = len(_connected())
        return {'paired': True, 'need': '' if count else 'connect_address'}
    finally:
        _LOCK.release()


def _installed_version(serial, package):
    """The installed versionName, '' if installed without one, or None if the package is missing."""
    if 'package:' not in run('-s', serial, 'shell', 'pm', 'path', package):
        return None
    match = VERSION_NAME.search(run('-s', serial, 'shell', 'dumpsys', 'package', package))
    return match.group(1) if match else ''


def _verified(entry):
    digest = hashlib.sha256()
    with open(entry['path'], 'rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest() == entry['sha256']


def _sync_app(serial, app, entry):
    package = app['package']
    installed = _installed_version(serial, package)
    if entry and installed != entry['version']:
        if not _verified(entry):
            raise SyncError('The server copy does not match its checksum.')
        # -d lets the install go to an older approved version, which is how an app is reverted.
        output = run('-s', serial, 'install', '-r', '-d', str(entry['path']), timeout=900)
        if 'Success' not in output:
            raise SyncError('Install failed: %s' % output.strip()[-200:])
        installed = entry['version']
    if installed is None:
        return {'state': 'missing', 'version': ''}
    wanted = 'enable' if app['enabled'] else 'disable-user'
    output = run('-s', serial, 'shell', 'pm', wanted, '--user', '0', package)
    match = NEW_STATE.search(output)
    if not match or match.group(1) != ('enabled' if app['enabled'] else 'disabled-user'):
        return {'state': 'error', 'version': installed}
    return {'state': 'enabled' if app['enabled'] else 'disabled', 'version': installed}


def sync(device_id, client):
    """Sync one app to one paired phone."""
    if client not in devices.DEVICE_PACKAGES:
        raise SyncError('Unknown app.')
    if not _LOCK.acquire(blocking=False):
        raise SyncError('A sync is already running.')
    try:
        serial = _connected().get(device_id)
        if serial is None:
            raise SyncError('The phone is not reachable. Turn on Wireless debugging on it and try again.')
        app = devices.app_settings(device_id, client)
        try:
            result = _sync_app(serial, app, devices.manifest()['apps'].get(client))
        except (SyncError, OSError):
            devices.report(device_id, {'apps': {client: {'state': 'error', 'version': ''}}})
            raise
        devices.report(device_id, {'apps': {client: result}})
        if result['state'] == 'error':
            raise SyncError('The phone refused to change the app.')
        return result
    finally:
        _LOCK.release()
