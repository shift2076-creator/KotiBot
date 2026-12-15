"""Discover official releases and publish verified local copies automatically; only the Devices version pin needs Admin approval."""
import fcntl
import functools
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
import time
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener
import zipfile
from packaging.version import Version, InvalidVersion
from .errors import AccountError as ValidationError

CLIENTS = {'android': ('Android app', '.apk', 'application/vnd.android.package-archive'),
           'firefox': ('Firefox extension', '.xpi', 'application/x-xpinstall'),
           'fdroid': ('F-Droid app', '.apk', 'application/vnd.android.package-archive'),
           'adaway': ('AdAway app', '.apk', 'application/vnd.android.package-archive'),
           'fennec': ('Firefox app', '.apk', 'application/vnd.android.package-archive'),
           'jellyfin': ('Jellyfin app', '.apk', 'application/vnd.android.package-archive'),
           'organicmaps': ('Organic Maps app', '.apk', 'application/vnd.android.package-archive'),
           'vibrdrome': ('Vibrdrome app', '.apk', 'application/vnd.android.package-archive')}
# Prefix for the file name a vault user downloads, e.g. Bitwarden-2026.10.0.apk.
DOWNLOAD_NAMES = {'android': 'Bitwarden', 'firefox': 'Bitwarden', 'fdroid': 'F-Droid', 'adaway': 'AdAway', 'fennec': 'Firefox', 'jellyfin': 'Jellyfin', 'organicmaps': 'OrganicMaps', 'vibrdrome': 'Vibrdrome'}
FIREFOX_ID = '{446900e4-71c2-419f-a6a7-df9c091e268b}'
MAX_SIZE = 256 * 1024 * 1024


_state = {'root': None, 'file': None, 'offline': lambda: False, 'notify': lambda *args, **kwargs: None}


def configure(root, state_file, *, offline=lambda: False, notify=lambda *args, **kwargs: None):
    """Where the verified downloads and the catalog file live, and how this module learns of offline mode and tells the Admin."""
    _state.update(root=Path(root), file=Path(state_file), offline=offline, notify=notify)


def cache_root():
    return _state['root']


def safe_url(url, *, download=False):
    p = urlsplit(url)
    if p.scheme != 'https' or p.username or p.password or p.port not in (None, 443) or p.fragment:
        raise ValidationError('Invalid official client URL.')
    hosts = ('api.github.com', 'github.com', 'release-assets.githubusercontent.com',
        'objects.githubusercontent.com', 'github-releases.githubusercontent.com',
        'addons.mozilla.org', 'addons.cdn.mozilla.net', 'addons.mozilla.net', 'f-droid.org',
        'archive.org')
    if p.hostname not in hosts:
        raise ValidationError('Unexpected official client download host.')
    return url


class OfficialRedirects(HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, message, headers, url):
        safe_url(url, download=True)
        return super().redirect_request(request, fp, code, message, headers, url)


def http_open(url):
    safe_url(url)
    return build_opener(ProxyHandler({}), OfficialRedirects()).open(Request(url, headers={
        'User-Agent': 'PiVault-client-check/1', 'Accept-Encoding': 'identity',
        'Accept': 'application/json,application/octet-stream;q=0.9'}), timeout=30)


def read_json(url, limit=2 * 1024 * 1024):
    with http_open(url) as response:
        data = response.read(limit + 1)
        if len(data) > limit:
            raise ValidationError('Official release metadata was too large.')
        return json.loads(data)


def _github_artifact_rule(repo, asset, url):
    p = urlsplit(url)
    if p.hostname != 'github.com' or not p.path.startswith('/%s/releases/download/' % repo) or not asset.fullmatch(p.path.rsplit('/', 1)[-1]):
        raise ValidationError('Unexpected Android release artifact.')


def _firefox_artifact_rule(url):
    p = urlsplit(url)
    if p.hostname != 'addons.mozilla.org' or not p.path.startswith('/firefox/downloads/file/') or not p.path.endswith('.xpi'):
        raise ValidationError('Unexpected Firefox release artifact.')


# Each client in CLIENTS needs one entry in ARTIFACT_RULES, DISCOVERERS and ARCHIVE_CHECKS.
def _fdroid_artifact_rule(package_id, url):
    p = urlsplit(url)
    name = p.path.rsplit('/', 1)[-1]
    if p.hostname != 'f-droid.org' or not p.path.startswith('/repo/') or not name.startswith(package_id + '_') or not name.endswith('.apk'):
        raise ValidationError('Unexpected F-Droid release artifact.')


ARTIFACT_RULES = {'android': functools.partial(_github_artifact_rule, 'bitwarden/android', re.compile(r'com\.x8bit\.bitwarden\.apk')), 'firefox': _firefox_artifact_rule, 'fdroid': functools.partial(_fdroid_artifact_rule, 'org.fdroid.fdroid'), 'adaway': functools.partial(_fdroid_artifact_rule, 'org.adaway'), 'fennec': functools.partial(_fdroid_artifact_rule, 'org.mozilla.fennec_fdroid'), 'jellyfin': functools.partial(_fdroid_artifact_rule, 'org.jellyfin.mobile'), 'organicmaps': functools.partial(_fdroid_artifact_rule, 'app.organicmaps'), 'vibrdrome': functools.partial(_github_artifact_rule, 'ddmoney420/vibrdrome-android', re.compile(r'.+\.apk'))}


def validate_release(client, data):
    if client not in CLIENTS or set(data) != {'version', 'sha256', 'size', 'url', 'release_url'}:
        raise ValidationError('Invalid client release metadata.')
    try:
        version = Version(data['version'])
    except (InvalidVersion, TypeError):
        raise ValidationError('Invalid client version.') from None
    if version.is_prerelease or version.is_devrelease or len(data['version']) > 64:
        raise ValidationError('Only stable client releases can be offered.')
    if not re.fullmatch('[a-f0-9]{64}', data['sha256']):
        raise ValidationError('The official release has no valid SHA-256 digest.')
    if type(data['size']) is not int or not 0 < data['size'] <= MAX_SIZE:
        raise ValidationError('The official client package exceeds the allowed size.')
    safe_url(data['url']); safe_url(data['release_url'])
    ARTIFACT_RULES[client](data['url'])
    return data


def _discover_firefox():
    value = read_json('https://addons.mozilla.org/api/v5/addons/addon/bitwarden-password-manager/')
    if value.get('guid') != FIREFOX_ID:
        raise ValidationError('The Firefox add-on identity did not match Bitwarden.')
    current = value['current_version']; file = current['file']
    if file.get('status') != 'public':
        raise ValidationError('The Firefox package is not a published release.')
    return {'version': current['version'], 'sha256': file['hash'].removeprefix('sha256:'),
        'size': file['size'], 'url': file['url'],
        'release_url': 'https://addons.mozilla.org/en-US/firefox/addon/bitwarden-password-manager/'}


def _discover_github(repo, tag_suffix, asset):
    releases = read_json('https://api.github.com/repos/%s/releases?per_page=20' % repo)
    # Newest stable release that ships the APK. A newer release without it (Bitwarden's 2026.11.0
    # ships only the F-Droid build) is skipped; the Play build stays on the newest release that has it.
    for release in releases:
        if release.get('draft') or release.get('prerelease') or not release['tag_name'].endswith(tag_suffix):
            continue
        matches = [a for a in release['assets'] if asset.fullmatch(a['name'])]
        if not matches:
            continue
        if len(matches) != 1:
            raise ValidationError('The Android release must have exactly one matching APK.')
        found = matches[0]
        digest = found.get('digest', '')
        if not digest.startswith('sha256:'):
            raise ValidationError('The Android release has no upstream SHA-256 digest.')
        return {'version': release['tag_name'].removeprefix('v').removesuffix(tag_suffix),
            'sha256': digest[7:], 'size': found['size'], 'url': found['browser_download_url'],
            'release_url': release['html_url']}
    raise ValidationError('No recent stable release has the Android APK.')


FDROID_INDEX_URL = 'https://f-droid.org/repo/index-v2.json'
FDROID_INDEX_LIMIT = 128 * 1024 * 1024
_INDEX_CACHE = {}


def fdroid_index():
    # One index read serves every F-Droid client in a maintenance run; maintain() clears the cache.
    if 'index' not in _INDEX_CACHE:
        _INDEX_CACHE['index'] = read_json(FDROID_INDEX_URL, limit=FDROID_INDEX_LIMIT)
    return _INDEX_CACHE['index']


FDROID_BUILD_SUFFIX = re.compile(r'-(ose|FDroid)$')


def _discover_fdroid(package_id):
    package = fdroid_index().get('packages', {}).get(package_id)
    if not package:
        raise ValidationError('The F-Droid index does not list ' + package_id + '.')
    versions = sorted(package.get('versions', {}).values(),
        key=lambda value: value.get('manifest', {}).get('versionCode', 0), reverse=True)
    for version in versions:
        try:
            name = FDROID_BUILD_SUFFIX.sub('', version['manifest']['versionName']); parsed = Version(name)
        except (InvalidVersion, TypeError, KeyError):
            continue
        if parsed.is_prerelease or parsed.is_devrelease:
            continue
        file = version['file']
        return {'version': name, 'sha256': file['sha256'], 'size': file['size'],
            'url': 'https://f-droid.org/repo/' + file['name'].lstrip('/'),
            'release_url': 'https://f-droid.org/packages/' + package_id + '/'}
    raise ValidationError('The F-Droid index has no stable release of ' + package_id + '.')


DISCOVERERS = {'android': functools.partial(_discover_github, 'bitwarden/android', '-bwpm', re.compile(r'com\.x8bit\.bitwarden\.apk')), 'firefox': _discover_firefox, 'fdroid': functools.partial(_discover_fdroid, 'org.fdroid.fdroid'), 'adaway': functools.partial(_discover_fdroid, 'org.adaway'), 'fennec': functools.partial(_discover_fdroid, 'org.mozilla.fennec_fdroid'), 'jellyfin': functools.partial(_discover_fdroid, 'org.jellyfin.mobile'), 'organicmaps': functools.partial(_discover_fdroid, 'app.organicmaps'), 'vibrdrome': functools.partial(_discover_github, 'ddmoney420/vibrdrome-android', '', re.compile(r'.+\.apk'))}



def discover(client):
    return validate_release(client, DISCOVERERS[client]())


# ---- the catalog: what is current, previous and latest for each client, kept in one private JSON file.

def _load():
    try:
        data = json.loads(_state['file'].read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _save(data):
    path = _state['file']
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix='.clients-')
    with os.fdopen(handle, 'w') as stream:
        json.dump(data, stream)
    os.replace(temporary, path)


def _release(client, data):
    """One release as a plain object: version, sha256, size, url, release_url, id, client."""
    return type('Release', (), {**data, 'client': client})() if data else None


def _entry(data, client):
    return data.setdefault(client, {'current': None, 'previous': None, 'latest': None, 'checked_at': None, 'last_error': ''})


def record_release(client, data):
    validate_release(client, data)
    identity = hashlib.sha256(json.dumps({'client': client, **data}, sort_keys=True).encode()).hexdigest()
    catalog = _load()
    package = _entry(catalog, client)
    package['checked_at'], package['last_error'] = time.time(), ''
    current = package['current']
    if not (current and Version(data['version']) < Version(current['version'])):
        package['latest'] = {'id': identity, **data}
    _save(catalog)


def release_path(release):
    if release.client not in CLIENTS or not re.fullmatch('[a-f0-9]{64}', release.sha256):
        raise ValidationError('Invalid cached release identity.')
    return cache_root() / (release.client + '-' + release.sha256 + CLIENTS[release.client][1])


def download_filename(client, version):
    return DOWNLOAD_NAMES[client] + '-' + version + CLIENTS[client][1]


def _is_cache_blob(name):
    return any(re.fullmatch(re.escape(client) + '-[a-f0-9]{64}' + re.escape(extension), name)
               for client, (_, extension, _) in CLIENTS.items())


def _check_firefox_archive(archive, release):
    if archive.getinfo('manifest.json').file_size > 1024 * 1024:
        raise ValidationError('Invalid Firefox manifest.')
    manifest = json.loads(archive.read('manifest.json'))
    gecko = manifest.get('browser_specific_settings', manifest.get('applications', {})).get('gecko', {})
    if gecko.get('id') != FIREFOX_ID or manifest.get('version') != release.version:
        raise ValidationError('The Firefox package identity or version did not match.')
    names = [name.lower() for name in archive.namelist()]
    if not any(name.startswith('meta-inf/') and name.endswith(('.rsa', '.sig')) for name in names):
        raise ValidationError('The Firefox package has no retained signing data.')


def _check_android_archive(archive, release):
    if 'AndroidManifest.xml' not in archive.namelist():
        raise ValidationError('The Android package is not an APK.')


ARCHIVE_CHECKS = {'android': _check_android_archive, 'firefox': _check_firefox_archive, 'fdroid': _check_android_archive, 'fennec': _check_android_archive, 'adaway': _check_android_archive, 'jellyfin': _check_android_archive, 'organicmaps': _check_android_archive, 'vibrdrome': _check_android_archive}


def verify_package(path, release):
    if path.stat().st_size != release.size:
        raise ValidationError('Client package size does not match the approved release.')
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    if digest.hexdigest() != release.sha256:
        raise ValidationError('Client package checksum does not match the approved release.')
    with zipfile.ZipFile(path) as archive:
        ARCHIVE_CHECKS[release.client](archive, release)


def _quiet(message):
    pass


def fetch(release, progress=_quiet):
    # Download and verify a discovered release into the local cache. Downloads are automatic; only the Devices version pin needs an Admin-approved release.
    destination = release_path(release)
    if destination.is_file() and not destination.is_symlink():
        try:
            verify_package(destination, release)
            return destination
        except ValidationError:
            destination.unlink(missing_ok=True)
    data = {key: getattr(release, key) for key in ('version', 'sha256', 'size', 'url', 'release_url')}
    validate_release(release.client, data)
    cache_root().mkdir(mode=0o750, parents=True, exist_ok=True)
    if shutil.disk_usage(cache_root()).free < release.size * 2 + 32 * 1024 * 1024:
        raise ValidationError('Insufficient space for a verified client download.')
    fd, temporary = tempfile.mkstemp(prefix='.client-', dir=cache_root())
    try:
        progress('Downloading ' + CLIENTS[release.client][0] + ' ' + release.version + ': '
                 + str(release.size // (1024 * 1024)) + ' MB')
        with os.fdopen(fd, 'wb') as output, http_open(release.url) as response:
            written = 0
            reported = 0
            while chunk := response.read(1024 * 1024):
                written += len(chunk)
                if written - reported >= 8 * 1024 * 1024:
                    reported = written
                    progress('  ' + str(written // (1024 * 1024)) + ' of ' + str(release.size // (1024 * 1024)) + ' MB')
                if written > release.size:
                    raise ValidationError('Client download exceeded the approved size.')
                output.write(chunk)
            output.flush(); os.fsync(output.fileno())
        verify_package(Path(temporary), release)
        os.chmod(temporary, 0o444)
        os.replace(temporary, destination)
    finally:
        Path(temporary).unlink(missing_ok=True)
    return destination



def prune_cache():
    # Keep the approved copies and the newest discovered copy; remove only this cache's other blobs.
    keep = {str(release_path(_release(client, value))) for client, package in _load().items()
            for value in (package.get('current'), package.get('previous'), package.get('latest')) if value}
    for path in cache_root().iterdir():
        if _is_cache_blob(path.name) and str(path) not in keep:
            path.unlink(missing_ok=True)


def apply_release(release, progress=_quiet):
    # Only the scheduled maintenance run uses this, never a web page.
    catalog = _load()
    current = _entry(catalog, release.client)['current']
    if current and Version(current['version']) > Version(release.version):
        return False
    fetch(release, progress)
    catalog = _load()
    package = _entry(catalog, release.client)
    package['previous'] = package['current']
    package['current'] = {key: getattr(release, key) for key in ('id', 'version', 'sha256', 'size', 'url', 'release_url')}
    _save(catalog)
    prune_cache()
    return True


class ClientRunBusy(Exception):
    """Raised when another client maintenance run already holds the lock."""


def maintain(check_only=False, progress=_quiet):
    notify = _state['notify']
    if _state['offline']():
        # Every step needs the internet; offline mode pauses them without raising notices.
        return []
    cache_root().mkdir(mode=0o750, parents=True, exist_ok=True)
    _INDEX_CACHE.clear()
    with (cache_root() / '.maintenance.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            # Another run (the nightly job or an install check) is already doing this work.
            raise ClientRunBusy() from None
        errors = []
        today = time.strftime('%Y-%m-%d')
        # Downloads are automatic: each package's newest verified release is published without approval.
        pending = [] if check_only else [
            _release(client, package['latest']) for client, package in _load().items()
            if package.get('latest') and package['latest'] != package.get('current')]
        for release in pending:
            try:
                apply_release(release, progress)
            except Exception:
                errors.append(release.client)
                notify('clients', 'apply-' + release.id, CLIENTS[release.client][0] + ' update failed',
                       'The approved download could not be verified or published. The previous local copy is retained; maintenance will retry.',
                       level='error')
        for client in CLIENTS:
            progress('Checking ' + CLIENTS[client][0])
            try:
                record_release(client, discover(client))
                progress('  checked')
            except Exception:
                progress('  check failed')
                errors.append(client)
                catalog = _load()
                _entry(catalog, client)['last_error'] = 'The official release could not be checked. The previous copy is retained.'
                _save(catalog)
                notify('clients', 'check-' + client + '-' + today, CLIENTS[client][0] + ' release check failed',
                       'The official release could not be checked. The previous copy is retained.', level='warning')
        if not check_only:
            # Downloads are automatic and verified; only installing a release waits for Admin approval.
            for client, package in _load().items():
                if not package.get('latest'):
                    continue
                try:
                    fetch(_release(client, package['latest']), progress)
                except Exception:
                    errors.append(client)
                    notify('clients', 'fetch-' + client + '-' + today, CLIENTS[client][0] + ' download failed',
                           'The latest release could not be downloaded or verified. Nothing is installed from it.',
                           level='warning')
            prune_cache()
        if not errors:
            # A clean run means the earlier check and download failures no longer apply.
            notify('clients', None, None, None, resolve=True)
        return sorted(set(errors))


def client_rows():
    catalog = _load()
    rows = []
    for client, (label, _, _) in CLIENTS.items():
        package = catalog.get(client) or {}
        current, latest = package.get('current'), package.get('latest')
        available = bool(current and release_path(_release(client, current)).is_file())
        pending = bool(latest and latest != current)
        status = 'Up to date' if available and not pending else 'Not downloaded'
        if pending:
            status = 'Download pending · retries at 2:00 AM'
        if package.get('last_error'):
            status = 'Check failed · local copy retained' if available else 'Check failed'
        rows.append({'key': client, 'label': label, 'current': current['version'] if current else '—',
                     'latest': latest['version'] if latest else '—', 'checked_at': package.get('checked_at'),
                     'error': package.get('last_error') or '', 'status': status, 'available': available})
    return rows


def current_release(client):
    """The approved release of a client, or None."""
    current = (_load().get(client) or {}).get('current')
    return _release(client, current) if current else None
