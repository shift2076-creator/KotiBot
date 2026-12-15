"""Install KotiBot's account setup on the existing KotiBot host (retire the old Users portal).

Installs enrollment, personal vaults and approval-based local client downloads.
Other native tool integrations and all-service SSO remain separate work.
"""
import contextlib
import fcntl
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import pwd
import re
import secrets
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
from datetime import datetime, timezone

try:
    import yaml
except ImportError:
    raise SystemExit('The Pi needs its existing python3-yaml package. Nothing was installed.')

from configuration import (KOTIBOT_HOME, PORTAL_HOST, PORTAL_PORT, PORTAL_SITE, SERVICE, VAULT_PORT, publish_vault_port, retire_portal, retire_radicale,
                           apps_caddyfile, portal_caddyfile, private_vault_admin, verify_routes)
from native import vault_configuration, maintenance_units, services_units
import gate
import sso

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'subsystems/services'))
import services_host

ROOT = Path('/srv/pi-server')
CONFIG = ROOT / 'config'
COMPOSE = Path('/home/snx/pi-services/docker-compose.yml')
CADDY = 'caddy'
LABEL = 'users-installer'
SOURCE = Path(__file__).resolve().parents[2]  # Repository (payload) root.
MODEL = Path('/proc/device-tree/model')
SYSTEMD_DIR = Path('/etc/systemd/system')
JOBS_DIR = Path('/srv/disk1/kotibot/jobs')
# Timers that ran nightly work on their own; the one maintenance timer replaces them all.
LEGACY_TIMERS = ('pivault-maintenance.timer', 'pivault-cinema.timer', 'pivault-music.timer', 'kotibot-cinema.timer',
                 'kotibot-music.timer', 'pivault-nightly-chain.timer', 'pivault-nightly-batch.timer')
MAINTENANCE_TIMER = 'kotibot-maintenance.timer'
RUN_NOW_PATH = 'kotibot-run-now.path'
SERVICES_PATH = 'kotibot-services.path'
# Tells the Jobs window that the host watches for Run now requests.
RUN_NOW_MARKER = '.runs/run-now-ready'
# Units under the old product name. The maintenance pair and the old timers are removed; the Music and Video
# services were installed on the Pi by their own scripts, so they are carried over to the new name.
RETIRED_UNITS = ('pivault-maintenance.service', 'pivault-maintenance.timer', 'pivault-cinema.timer', 'pivault-music.timer')
RENAMED_SERVICES = (('pivault-music.service', 'kotibot-music.service'), ('pivault-cinema.service', 'kotibot-cinema.service'))
LOCK_FILE = Path('/run/lock/kotibot-users-install.lock')


BACKUPS_KEPT = 5
BACKUP_NAME = re.compile(r'\d{8}T\d{6}Z-[0-9a-f]{6}')

def prune_old_backups(folder, keep=BACKUPS_KEPT):
    """Delete all but the newest `keep` backups this installer made; return how many were removed.

    Each run keeps a copy of the files it changes, and nothing removed the old copies, so
    they could fill the SD card. Only folders named like this installer's own timestamps are touched; links,
    files and hand-made backups beside them are left alone. Names sort by time, so the newest sort last.
    """
    try:
        found = sorted(entry for entry in Path(folder).iterdir()
                       if BACKUP_NAME.fullmatch(entry.name) and entry.is_dir() and not entry.is_symlink())
    except OSError:
        return 0
    old = found[:-keep] if keep > 0 else found
    for entry in old:
        shutil.rmtree(entry)
    return len(old)


class InstallError(Exception):
    pass


def say(message):
    print(message, flush=True)


# Full output of this installation, written to one log file on the Pi. Opened by main().
STAGE_LOG = None
LOG_DIR = Path('/home/snx/Downloads')
# Background colours for the stage bar. ANSI codes reach the terminal through the SSH relay.
COLOURS = {'green': '42', 'yellow': '43', 'red': '41'}
WARNING = re.compile(r'\bWARNING\b')
ERROR = re.compile(r'\b(ERROR|CRITICAL|FAILED|FAIL)\b|Traceback \(most recent call last\)')
BLOCK_START = re.compile(r'^(ERROR|FAIL): |Traceback \(most recent call last\)')


def open_install_log():
    global STAGE_LOG
    owner = pwd.getpwnam('snx')
    LOG_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chown(LOG_DIR, owner.pw_uid, owner.pw_gid)
    path = LOG_DIR / ('kotibot-install-' + datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S') + '.log')
    STAGE_LOG = open(path, 'x', encoding='utf-8')
    os.chmod(path, 0o600)
    os.chown(path, owner.pw_uid, owner.pw_gid)
    say('Full installation output: ' + str(path))


def close_install_log():
    global STAGE_LOG
    if STAGE_LOG is not None:
        STAGE_LOG.close()
        STAGE_LOG = None


def duration(seconds):
    total = int(seconds)
    return f'{total // 60}m {total % 60:02d}s'


HEARTBEAT_SECONDS = 10


def show_timer(title, started, count, done, enabled):
    # A new line every few seconds, so a long stage shows that it is still working. It is a plain line, not a
    # \r rewrite: the SSH relay and some terminals show nothing until a newline arrives.
    if not enabled:
        return
    while not done.wait(HEARTBEAT_SECONDS):
        say(f'  {title}: still running, {duration(time.monotonic() - started)}, {count[0]} lines of output')


@contextlib.contextmanager
def heartbeat(title):
    """Print a progress line every few seconds while a step with no output of its own (a big copy) runs."""
    started = time.monotonic()
    done = threading.Event()
    say(f'{title}…')

    def beat():
        while not done.wait(HEARTBEAT_SECONDS):
            say(f'  {title}: still working, {duration(time.monotonic() - started)}')

    thread = threading.Thread(target=beat, daemon=True)
    thread.start()
    try:
        yield
    finally:
        done.set()
        thread.join()
    say(f'{title}: done in {duration(time.monotonic() - started)}.')


def run_stage(title, args, *, cwd=None, timeout=180, progress=True):
    """Run one long command as a stage.

    The full output goes to the installation log. The terminal shows a timer while the stage runs, then one
    green, yellow or red bar, then only the warning and error lines. Red means the command failed.
    """
    if STAGE_LOG is not None:
        STAGE_LOG.write(f'== {title} ==\n')
    started = time.monotonic()
    count = [0]
    done = threading.Event()
    timed_out = threading.Event()
    kept = []
    flagged = False
    in_block = False
    try:
        process = subprocess.Popen(args, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding='utf-8', errors='replace', bufsize=1)
    except OSError as error:
        raise InstallError(f'{args[0]} could not complete ({type(error).__name__}).') from None
    watchdog = threading.Timer(timeout, lambda: (timed_out.set(), process.kill()))
    watchdog.start()
    timer = threading.Thread(target=show_timer, args=(title, started, count, done, progress), daemon=True)
    timer.start()
    try:
        for raw in process.stdout:
            line = raw.rstrip('\n')
            count[0] += 1
            if STAGE_LOG is not None:
                STAGE_LOG.write(line + '\n')
            if BLOCK_START.search(line):
                # An error or failed test: keep its traceback, up to the blank line that ends it.
                in_block, flagged = True, True
                kept.append(line)
            elif in_block and line.strip() and not line.startswith('===='):
                kept.append(line)
            else:
                in_block = False
                if WARNING.search(line) or ERROR.search(line):
                    flagged = True
                    kept.append(line)
    finally:
        watchdog.cancel()
        if process.poll() is None:
            process.kill()
        code = process.wait()
        process.stdout.close()
        done.set()
        timer.join()
    failed = timed_out.is_set() or code != 0
    colour = 'red' if failed else 'yellow' if flagged else 'green'
    if STAGE_LOG is not None:
        STAGE_LOG.write(f'== {title}: {colour}, exit {code} ==\n')
    # ANSI: set background colour, erase the line (fills it to the edge), reset.
    say(f'\033[{COLOURS[colour]}m\033[K\033[0m')
    verdict = 'failed' if failed else 'passed, with warnings or logged errors below' if flagged else 'passed'
    say(f'{title}: {verdict} in {duration(time.monotonic() - started)}.')
    for line in kept:
        say(line)
    if timed_out.is_set():
        raise InstallError(f'{args[0]} could not complete (timed out).')
    if code:
        raise InstallError(f'{args[0]} failed during installation (exit {code}).')


def run(args, *, cwd=None, data=None, stage=None, timeout=180):
    if cwd is None and args[:2] == ['docker', 'compose']:
        cwd = COMPOSE.parent
    if stage:
        return run_stage(stage, args, cwd=cwd, timeout=timeout)
    try:
        value = subprocess.run(args, cwd=cwd, input=data, text=True,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise InstallError(f'{args[0]} could not complete ({type(error).__name__}).') from None
    if value.returncode:
        # Do not echo raw app/configuration output; it can contain credentials.
        step = ' '.join([word for word in args if not word.startswith('-') and '/' not in word][:5])
        raise InstallError(f'{step} failed during installation (exit {value.returncode}).')
    return value.stdout or ''


def inspect(name, *, missing=False):
    value = subprocess.run(['docker', 'inspect', name], text=True, capture_output=True)
    if value.returncode:
        if missing and 'No such object' in value.stderr:
            return None
        raise InstallError('Cannot inspect the expected Docker container: ' + name)
    return json.loads(value.stdout)[0]


def container_path(container, destination):
    for mount in container.get('Mounts', []):
        target = Path(mount['Destination'])
        wanted = Path(destination)
        if wanted == target or target in wanted.parents:
            return Path(mount['Source']) / wanted.relative_to(target)
    raise InstallError('The expected mounted configuration is missing: ' + destination)


def write_file(path, content, *, mode=0o600):
    """Write existing bind-mounted files in place so Docker sees the same inode."""
    payload = content.encode() if isinstance(content, str) else content
    if path.is_symlink():
        raise InstallError('Refusing to replace a symbolic-link configuration: ' + str(path))
    if path.exists():
        with path.open('r+b') as handle:
            handle.seek(0)
            handle.write(payload)
            handle.truncate()
            handle.flush()
            os.fsync(handle.fileno())
    else:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
        with os.fdopen(fd, 'wb') as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())


def restore_file(path, snapshot):
    if snapshot is None:
        path.unlink(missing_ok=True)
        return
    content, metadata = snapshot
    write_file(path, content)
    os.chown(path, metadata.st_uid, metadata.st_gid)
    os.chmod(path, stat.S_IMODE(metadata.st_mode))


def snapshot(path):
    if path.is_symlink():
        raise InstallError('Expected a regular configuration file: ' + str(path))
    return (path.read_bytes(), path.stat()) if path.exists() else None


def compose_service(document, container):
    labels = container.get('Config', {}).get('Labels', {}) or {}
    name = labels.get('com.docker.compose.service')
    if name not in document.get('services', {}):
        raise InstallError('Caddy is not managed by the expected pi-services Compose file.')
    paths = labels.get('com.docker.compose.project.config_files', '')
    # Standalone docker-compose records the file as given (often relative to the
    # project folder), so resolve each entry against the recorded working directory.
    folder = Path(labels.get('com.docker.compose.project.working_dir', '') or '/')
    if paths and COMPOSE not in [folder / item.strip() for item in paths.split(',')]:
        raise InstallError('The active Caddy container uses a different Compose file.')
    project = labels.get('com.docker.compose.project')
    if not project:
        raise InstallError('Cannot identify the existing Compose project.')
    return document['services'][name], project


def adapt(candidate):
    # Caddy parses its own syntax. Credentials/TLS data are never printed.
    remote = '/tmp/pivault-users-candidate-' + secrets.token_hex(8) + '.caddy'
    try:
        run(['docker', 'cp', str(candidate), CADDY + ':' + remote])
        value = run(['docker', 'exec', CADDY, 'caddy', 'adapt', '--config', remote,
                     '--adapter', 'caddyfile'])
        result = json.loads(value)
        run(['docker', 'exec', CADDY, 'caddy', 'validate', '--config', remote,
             '--adapter', 'caddyfile'])
        return result
    finally:
        subprocess.run(['docker', 'exec', CADDY, 'rm', '-f', remote], capture_output=True)


def install_jobs(jobs_root, builtin, uid, gid, video_enabled):
    """Put the built-in nightly jobs in the jobs folder, owned by root, so they alone run as root."""
    jobs_root.mkdir(parents=True, exist_ok=True)
    state = jobs_root / '.state'
    state.mkdir(exist_ok=True)
    os.chown(state, uid, gid)
    # Scripts submitted from the Jobs window wait here until the owner approves them on the Pi; nothing runs from it.
    pending = jobs_root / '.pending'
    pending.mkdir(exist_ok=True)
    os.chown(pending, uid, gid)
    os.chmod(pending, 0o700)
    (jobs_root / '.runs').mkdir(exist_ok=True)
    # The Users portal's own download job is gone with the portal; KotiBot's job (kotibot-client-downloads) does it.
    shutil.rmtree(jobs_root / 'client-downloads', ignore_errors=True)
    for source in sorted(builtin.iterdir()):
        target = jobs_root / source.name
        target.mkdir(exist_ok=True)
        os.chown(target, 0, 0)
        os.chmod(target, 0o755)
        for part in sorted(source.iterdir()):
            if not part.is_file():
                continue
            mode = 0o755 if part.name == 'run' else 0o644
            write_file(target / part.name, part.read_text(), mode=mode)
            os.chmod(target / part.name, mode)
            os.chown(target / part.name, 0, 0)
    # A person who had video scheduling off keeps it off; the owner can change it in the Jobs window.
    seed = state / 'video.json'
    if not seed.exists():
        write_file(seed, json.dumps({'enabled': bool(video_enabled)}) + '\n', mode=0o644)
        os.chown(seed, uid, gid)


def unit_flag(flag, name):
    return subprocess.run(['systemctl', flag, '--quiet', name], capture_output=True).returncode == 0


def caddy_root_certificate():
    # The public root certificate only. The CA private key stays in Caddy's data directory.
    ca = None
    caddy = inspect(CADDY)
    for mount in caddy.get('Mounts', []):
        if mount['Destination'] == '/data':
            candidate = Path(mount['Source']) / 'caddy/pki/authorities/local/root.crt'
            if candidate.is_file():
                ca = candidate
    if ca is None:
        raise InstallError('Cannot verify the existing Caddy local CA certificate.')
    return ca


def publish_kotibot_root_certificate(config_dir=Path('/srv/disk1/kotibot')):
    # KotiBot's Settings offers the same public root certificate. It reads it from a read-only folder, never the key.
    # A folder is mounted rather than the file, because Docker creates a directory for a missing file mount.
    # Nothing is written when KotiBot is not installed.
    if not config_dir.is_dir():
        return
    folder = config_dir / 'pki'
    folder.mkdir(mode=0o755, exist_ok=True)
    os.chmod(folder, 0o755)
    target = folder / 'kotibot-root.crt'
    target.write_bytes(caddy_root_certificate().read_bytes())
    os.chmod(target, 0o644)


def retire_old_units():
    for old, new in RENAMED_SERVICES:
        source, target = SYSTEMD_DIR / old, SYSTEMD_DIR / new
        if source.is_file():
            if not target.exists():
                write_file(target, source.read_text(), mode=0o644)
            source.unlink()
    for name in RETIRED_UNITS:
        (SYSTEMD_DIR / name).unlink(missing_ok=True)


def wait_listening(port, timeout=60):
    # "docker compose up" returns when Caddy has started, not when it accepts connections.
    deadline = time.monotonic() + timeout
    while True:
        try:
            with socket.create_connection((PORTAL_HOST, port), timeout=2):
                return
        except OSError:
            if time.monotonic() > deadline:
                raise InstallError('Caddy did not accept connections on port ' + str(port) + '.') from None
            time.sleep(1)


def app_gate(project, caddy_name, caddyfile):
    """Pocket ID in front of Music and Library. A problem here is reported and leaves the rest in place."""
    compose = ['docker', 'compose', '--project-directory', str(COMPOSE.parent), '-p', project, '-f', str(COMPOSE)]
    if not Path('/srv/disk1/kotibot/credentials/pocket-id-client').is_file():
        return say('Music and Library sign-in left as it is: KotiBot has no Pocket ID client yet.')

    def validate(text):
        with tempfile.TemporaryDirectory() as work:
            candidate = Path(work) / 'Caddyfile'
            candidate.write_text(text)
            adapt(candidate)

    def clear():
        try:
            run(['docker', 'network', 'rm', project + '_' + gate.NETWORK])
        except InstallError:
            pass  # There is none.

    def reload():
        wait_listening(PORTAL_PORT)
        run(['docker', 'exec', CADDY, 'caddy', 'reload', '--config', '/etc/caddy/Caddyfile', '--adapter', 'caddyfile'])

    try:
        gate.install(
            compose=COMPOSE, caddyfile=caddyfile, calibre_db=CONFIG / 'calibre-web/app.db', caddy_name=caddy_name,
            parse=yaml.safe_load, dump=lambda value: yaml.safe_dump(value, sort_keys=False), validate=validate,
            write=write_file, check=gate.probe, say=say, reload=reload, clear=clear,
            up=lambda name: run(compose + ['up', '-d', '--no-deps', name], stage='Gate: ' + name, timeout=300),
            stop=lambda name: run(compose + ['stop', name], stage='Gate: stop ' + name, timeout=120))
    except (Exception, SystemExit) as error:
        say('ERROR: Music and Library sign-in setup FAILED and was undone, everything else is installed. '
            + str(error))


def single_sign_on(project):
    """App sign-in through Pocket ID. A problem here is reported and leaves the rest of the install in place."""
    compose = ['docker', 'compose', '--project-directory', str(COMPOSE.parent), '-p', project, '-f', str(COMPOSE)]

    def restart(name):
        run(compose + ['up', '-d', '--no-deps', '--force-recreate', name], stage='Restart ' + name, timeout=300)

    def connect(key):
        def call(method, path, body=None):
            # Looked up each time: a recreated container can get another address.
            networks = inspect('pocket-id')['NetworkSettings']['Networks'].values()
            address = next((item['IPAddress'] for item in networks if item.get('IPAddress')), '')
            if not address:
                raise sso.SetupError('Pocket ID has no network address yet.')
            return sso.PocketId('http://' + address + ':1411', key)(method, path, body)
        return call

    def check(service='paperless'):
        # The app itself must reach Pocket ID by name, with a certificate it trusts.
        command = ['curl', '-fsS', '-m', '15', '-o', '/dev/null', sso.DISCOVERY]
        if service == 'kotibot':  # Its image has Python and no curl.
            command = ['python', '-c', 'import urllib.request;urllib.request.urlopen(' + repr(sso.DISCOVERY)
                       + ',timeout=15).read()']
        for attempt in range(12):
            try:
                run(['docker', 'exec', service] + command)
                return
            except InstallError:
                if attempt == 11:
                    raise
                time.sleep(5)

    def portal_reaches(origin):
        code = 'import urllib.request;urllib.request.urlopen(' + repr(origin + '/.well-known/openid-configuration') \
            + ',timeout=15).read()'
        for attempt in range(12):
            try:
                run(['docker', 'exec', 'kotibot', 'python', '-c', code])
                return
            except InstallError:
                if attempt == 11:
                    raise
                time.sleep(5)

    try:
        spec = importlib.util.spec_from_file_location('add_paperless_sso', SOURCE / 'deploy/stack/paperless/add_paperless_sso.py')
        paperless = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(paperless)
        sso.setup_paperless(COMPOSE, Path(paperless.ENV_PATH), CONFIG / 'pocket-id/pocket-id.env', paperless,
                            parse=yaml.safe_load, restart=restart, connect=connect, check=check,
                            write=write_file, say=say)
    except (Exception, SystemExit) as error:
        say('ERROR: Paperless sign-in setup FAILED, everything else is installed. ' + str(error))
    try:
        sso.setup_apps(COMPOSE, CONFIG / 'pocket-id/pocket-id.env', sso.APPS, parse=yaml.safe_load,
                       restart=restart, connect=connect, check=check, write=write_file, say=say,
                       own=lambda path, uid: os.chown(path, uid, uid))
    except (Exception, SystemExit) as error:
        say('ERROR: single sign-on setup FAILED, everything else is installed. ' + str(error))
    try:
        sso.keep_admin_key(COMPOSE, CONFIG / 'pocket-id/pocket-id.env', CONFIG / 'users/native.json',
                           parse=yaml.safe_load, restart=restart, check=portal_reaches, write=write_file, say=say)
    except (Exception, SystemExit) as error:
        say('ERROR: automatic Pocket ID accounts FAILED to set up, everything else is installed. ' + str(error))


def portal_probe():
    """The old portal addresses must now send people to KotiBot, and the private gate must stay private."""
    ca = caddy_root_certificate()
    base = ['curl', '--silent', '--show-error', '--max-time', '15', '--cacert', str(ca), '--noproxy', '*',
            '--output', '/dev/null']
    answer = run(base + ['--write-out', '%{http_code} %{redirect_url}', PORTAL_SITE + '/join']).strip()
    code, _, where = answer.partition(' ')
    if code != '308' or not where.startswith(KOTIBOT_HOME.rstrip('/') + '/join'):
        raise InstallError('The old portal address did not send people to KotiBot.')
    code = run(base + ['--write-out', '%{http_code}', PORTAL_SITE + '/internal/gate']).strip()
    if code != '404':
        raise InstallError('The private gate was not blocked by Caddy.')


def install_portal():
    model = MODEL
    if not model.is_file() or 'Raspberry Pi 5' not in model.read_text(errors='replace'):
        raise InstallError('The target is not the expected Raspberry Pi 5. Nothing was installed.')
    owner = pwd.getpwnam('snx')
    uid, gid = owner.pw_uid, owner.pw_gid
    for command in ('docker', 'curl', 'systemctl', 'systemd-analyze'):
        if not shutil.which(command):
            raise InstallError(command + ' is required on KotiBot. Nothing was installed.')
    if not COMPOSE.is_file():
        raise InstallError('The expected pi-services Compose file does not exist.')

    say('Retiring the Users portal: KotiBot now handles joining, certificates, devices and notifications itself.')
    original_compose = yaml.safe_load(COMPOSE.read_text())
    caddy = inspect(CADDY)
    caddy_service, project = compose_service(original_compose, caddy)
    caddy_name = caddy['Config']['Labels']['com.docker.compose.service']
    caddyfile = container_path(caddy, '/etc/caddy/Caddyfile')
    # Check the active container actually uses the Caddyfile this installer edits.
    command = caddy.get('Config', {}).get('Cmd', [])
    if '/etc/caddy/Caddyfile' not in command:
        raise InstallError('The active Caddy process is not configured from its mounted Caddyfile.')
    before = {p: snapshot(p) for p in (COMPOSE, caddyfile)}
    # Names and ports chosen on KotiBot's Services page survive the rebuild.
    overrides_path = CONFIG / 'users/services.json'
    caddy_candidate = services_host.apply_overrides(
        apps_caddyfile(portal_caddyfile(caddyfile.read_text())), services_host.load(overrides_path))
    old_container = inspect(SERVICE, missing=True)
    if old_container and (old_container.get('Config', {}).get('Labels', {}) or {}).get('org.pivault.managed') != LABEL:
        raise InstallError('An unmanaged kotibot-users container already exists.')

    vault = inspect('vaultwarden')
    vault_plan = vault_configuration(original_compose, vault, CONFIG, container_path(vault, '/data'))
    if vault_plan['needs_restart']:
        image_reference = original_compose['services'][vault_plan['service']].get('image')
        if not image_reference or run(['docker', 'image', 'inspect', '--format', '{{.Id}}', image_reference]).strip() != vault.get('Image'):
            raise InstallError('The configured vault image differs from its running image. Review that image change separately before enrollment is installed.')
    if vault_plan['protect_admin']:
        caddy_candidate = private_vault_admin(caddy_candidate, vault_plan['public_url'])
    front_door = retire_radicale(publish_vault_port(vault_plan['document'], caddy_name), caddy_name)
    # A new published port needs the Caddy container recreated, not only reloaded.
    caddy_ports_changed = (front_door['services'][caddy_name].get('ports')
                           != original_compose['services'][caddy_name].get('ports'))
    candidate_document = retire_portal(front_door)
    runtime_path = ROOT / 'users/maintenance.py'
    maintenance_config = CONFIG / 'users/maintenance.json'
    services_helper = ROOT / 'users/services_host.py'
    units = {**maintenance_units(runtime_path, JOBS_DIR),
             **services_units(services_helper, JOBS_DIR, overrides_path)}
    for path in [*vault_plan['files'], runtime_path, maintenance_config, JOBS_DIR / RUN_NOW_MARKER, services_helper,
                 *(SYSTEMD_DIR / name for name in (*units, *RETIRED_UNITS,
                                                   *(name for pair in RENAMED_SERVICES for name in pair)))]:
        before[path] = snapshot(path)
    timer_before = {name: {'enabled': unit_flag('is-enabled', name), 'active': unit_flag('is-active', name)}
                   for name in (*LEGACY_TIMERS, MAINTENANCE_TIMER, RUN_NOW_PATH, SERVICES_PATH)}
    old_maintenance = json.loads(maintenance_config.read_text()) if maintenance_config.is_file() else {}
    cinema_enabled = (any(flag for name in ('pivault-cinema.timer', 'kotibot-cinema.timer')
                          for flag in timer_before[name].values()) or old_maintenance.get('cinema_enabled', False))
    run(['systemd-analyze', 'calendar', '*-*-* 02:00:00 America/New_York'])

    with tempfile.TemporaryDirectory(prefix='.pivault-users-', dir=COMPOSE.parent) as work:
        work = Path(work)
        candidate_caddy = work / 'Caddyfile'
        candidate_caddy.write_text(caddy_candidate)
        candidate_compose = work / 'candidate.yml'
        candidate_compose.write_text(yaml.safe_dump(candidate_document, sort_keys=False))
        # Existing relative Compose paths must resolve against the original folder.
        cc = ['docker', 'compose', '--project-directory', str(COMPOSE.parent), '-p', project,
              '-f', str(candidate_compose)]
        live = ['docker', 'compose', '--project-directory', str(COMPOSE.parent), '-p', project,
                '-f', str(COMPOSE)]
        original_json = json.loads(run(['docker', 'exec', CADDY, 'caddy', 'adapt',
            '--config', '/etc/caddy/Caddyfile', '--adapter', 'caddyfile']))
        verify_routes(original_json, adapt(candidate_caddy),
                      protect_vault_admin=vault_plan['protect_admin'])
        backup = ROOT / 'backups/users' / (datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '-' + secrets.token_hex(3))
        backup.mkdir(mode=0o700, parents=True)
        os.chmod(backup, 0o700)
        for index, (path, value) in enumerate(before.items()):
            if value:
                (backup / (str(index) + '-' + path.name)).write_bytes(value[0])
        CONFIG.joinpath('users').mkdir(mode=0o700, parents=True, exist_ok=True)
        # The shared Admin switches folder: KotiBot writes the file in it and the nightly job reads it.
        site_dir = CONFIG / 'site'
        site_dir.mkdir(mode=0o755, exist_ok=True)
        os.chown(site_dir, uid, gid)
        os.chmod(site_dir, 0o755)
        notification_root = CONFIG / 'notifications'
        if notification_root.is_symlink():
            raise InstallError('Expected a real persistent data directory: ' + str(notification_root))
        if not notification_root.exists():
            notification_root.mkdir(mode=0o750)
            os.chown(notification_root, uid, gid)
        for path, value in vault_plan['files'].items():
            if path.parent == CONFIG / 'users':
                write_file(path, value)
                os.chmod(path, 0o640 if path.name == 'native.json' else 0o600)
                if path.name == 'native.json':
                    # KotiBot (uid 1000) reads the app admin keys here; nobody else can.
                    os.chown(path, 0, gid)
        run(cc + ['config', '--quiet'])

        started = False
        caddy_recreated = False
        vault_changed = False
        timers_changed = False
        try:
            write_file(COMPOSE, yaml.safe_dump(candidate_document, sort_keys=False))
            started = True
            for path, value in vault_plan['files'].items():
                if path.parent != CONFIG / 'users':
                    write_file(path, value)
            if vault_plan['needs_restart']:
                vault_changed = True
                run(live + ['up', '-d', '--no-deps', vault_plan['service']], stage='Vault service')
            write_file(caddyfile, caddy_candidate)
            if caddy_ports_changed:
                caddy_recreated = True
                run(live + ['up', '-d', '--no-deps', caddy_name], stage='Caddy ports')
                wait_listening(PORTAL_PORT)
                wait_listening(VAULT_PORT)
            else:
                run(['docker', 'exec', CADDY, 'caddy', 'reload', '--config',
                     '/etc/caddy/Caddyfile', '--adapter', 'caddyfile'])
            portal_probe()
            publish_kotibot_root_certificate()
            runtime_path.parent.mkdir(mode=0o755, parents=True, exist_ok=True)
            write_file(runtime_path, (SOURCE / 'subsystems/jobs/maintenance.py').read_text(), mode=0o700)
            write_file(maintenance_config, json.dumps({'cinema_enabled': bool(cinema_enabled), 'jobs_dir': str(JOBS_DIR)}, indent=2) + '\n')
            for name, contents in units.items():
                write_file(SYSTEMD_DIR / name, contents, mode=0o644)
            timers_changed = True
            run(['systemctl', 'daemon-reload'])
            install_jobs(JOBS_DIR, SOURCE / 'subsystems/jobs/builtin', uid, gid, cinema_enabled)
            for legacy in LEGACY_TIMERS:
                if timer_before[legacy]['enabled'] or timer_before[legacy]['active']:
                    run(['systemctl', 'disable', '--now', legacy])
            retire_old_units()
            run(['systemctl', 'daemon-reload'])
            run(['systemctl', 'enable', '--now', MAINTENANCE_TIMER])
            run(['systemctl', 'enable', '--now', RUN_NOW_PATH])
            write_file(JOBS_DIR / RUN_NOW_MARKER, '', mode=0o644)
            write_file(services_helper, (SOURCE / 'subsystems/services/services_host.py').read_text(), mode=0o700)
            run(['systemctl', 'enable', '--now', SERVICES_PATH])
            # Publishes what is running, which is also how KotiBot knows the helper is there.
            run(['python3', str(services_helper), '--jobs', str(JOBS_DIR), '--config', str(overrides_path)])
            if old_container:
                # Last, so a failure above leaves the portal running. Its data folder stays on disk, untouched.
                say('Stopping and removing the old Users portal container (its data folder stays on the Pi)…')
                run(['docker', 'rm', '-f', SERVICE])
        except BaseException:
            say('Installation did not finish. Restoring the previous live configuration…')
            recovery_errors = []
            for name in (MAINTENANCE_TIMER, RUN_NOW_PATH, SERVICES_PATH):
                if timers_changed and not before[SYSTEMD_DIR / name]:
                    # Disabled while its unit file still exists.
                    with contextlib.suppress(Exception):
                        run(['systemctl', 'disable', '--now', name])
            for path, value in before.items():
                try:
                    restore_file(path, value)
                except Exception:
                    recovery_errors.append(str(path))
            if timers_changed:
                try:
                    run(['systemctl', 'daemon-reload'])
                    for name, state in timer_before.items():
                        if not any(state.values()) and not (SYSTEMD_DIR / name).is_file():
                            continue
                        run(['systemctl', 'enable' if state['enabled'] else 'disable', name])
                        run(['systemctl', 'start' if state['active'] else 'stop', name])
                except Exception:
                    recovery_errors.append('maintenance timer state')
            if vault_changed:
                try:
                    run(live + ['up', '-d', '--no-deps', vault_plan['service']])
                    if not vault.get('State', {}).get('Running'):
                        run(live + ['stop', vault_plan['service']])
                except Exception:
                    recovery_errors.append('previous Vaultwarden container')
            try:
                if caddy_recreated:
                    run(live + ['up', '-d', '--no-deps', caddy_name])
                else:
                    run(['docker', 'exec', CADDY, 'caddy', 'reload', '--config',
                         '/etc/caddy/Caddyfile', '--adapter', 'caddyfile'])
            except Exception:
                recovery_errors.append('Caddy reload')
            if recovery_errors:
                say('Restoration needs review: ' + ', '.join(recovery_errors))
                say('Configuration backup: ' + str(backup))
            raise
        single_sign_on(project)
        app_gate(project, caddy_name, caddyfile)
        say('Installed: the Users portal is retired. Joining, certificates, devices and notifications are in KotiBot.')
        try:
            removed = prune_old_backups(ROOT / 'backups/users')
            if removed:
                say(f'Removed {removed} older installer backups; the newest {BACKUPS_KEPT} are kept.')
        except OSError as error:
            say(f'Older installer backups could not be removed ({type(error).__name__}); the installation is not affected.')
        say('Consolidated maintenance: 2:00 AM America/New_York. Client downloads are automatic; installing on devices stays manual.')
        say('One nightly job runs every enabled job in ' + str(JOBS_DIR) + ', one at a time. Video is ' + ('on.' if cinema_enabled else 'off, as it was before this installation.'))
        say('Pocket ID covers KotiBot, Paperless, Vaultwarden and Lychee.')
        say('HTTPS uses the existing Caddy certificates.')
        say('Next: deploy the KotiBot image block, which gives KotiBot the app keys and the invitation folder.')


def main():
    if os.geteuid() != 0:
        raise InstallError('Run this through the KotiBot installer, which authenticates sudo once.')
    with open(LOCK_FILE, 'w') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise InstallError('Another KotiBot installation is running.') from None
        open_install_log()
        try:
            install_portal()
        finally:
            close_install_log()


if __name__ == '__main__':
    try:
        main()
    except (InstallError, ValueError, KeyError, OSError) as error:
        print('KotiBot installation stopped: ' + str(error), file=sys.stderr)
        raise SystemExit(1)
