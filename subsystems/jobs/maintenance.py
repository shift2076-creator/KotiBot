"""The one nightly KotiBot job.

``kotibot-maintenance.timer`` starts this at 02:00. It runs every enabled job in the jobs folder, one at a
time, in ``order``. A job is a folder holding ``job.json`` (name, description, order, timeout_seconds) and an
executable ``run``. Pausing a job writes ``.state/<id>.json`` (``{"enabled": false}``); each run's result goes to
``.runs/<id>.json`` and its output to ``.runs/<id>.log``.

Run now: the Jobs window leaves an empty ``.state/<id>.run``; ``kotibot-run-now.path`` sees it and starts
``maintenance.py run-requested``. Only the file name is used, and only to pick a job already in the folder.
One lock keeps it and the nightly run from running jobs at the same time.

Who runs a job: only a job whose folder, ``run`` and ``job.json`` are owned by root and not writable by anyone
else runs as root (the built-in jobs the installer puts there). Every other job runs as ``snx`` through
``runuser``, so a script a person adds can never gain root.
"""
import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import shutil
import subprocess
import tempfile
from datetime import datetime, timezone

CONFIG = Path('/srv/pi-server/config/users/maintenance.json')
DEFAULT_JOBS = Path('/srv/disk1/kotibot/jobs')
JOB_ID = re.compile(r'^[a-z0-9][a-z0-9-]{0,63}$')
USER = 'snx'
DEFAULT_TIMEOUT = 6 * 3600
MAX_FILE = 16 * 1024
MAX_LOG = 64 * 1024
ENVIRONMENT = {'PATH': '/usr/local/bin:/usr/bin:/bin', 'HOME': '/home/snx', 'LANG': 'C.UTF-8'}


def publish_failure(step):
    # Standalone systemd job: it cannot import portal code, so it repeats the atomic inbox write from
    # jobs/cinema/cinema-notifications.py and app/portal/notifications.py. Keep the three in step.
    owner = pwd.getpwnam('snx')
    root = Path('/srv/pi-server/config/notifications/inbox')
    root.mkdir(mode=0o750, parents=True, exist_ok=True)
    key = datetime.now(timezone.utc).date().isoformat() + ':' + step
    identity = hashlib.sha256(('maintenance:' + key).encode()).hexdigest()
    value = {'version': 1, 'id': identity, 'source': 'maintenance', 'kind': 'service.notice',
        'level': 'warning', 'title': 'Nightly ' + step + ' needs review',
        'message': 'The scheduled job did not finish successfully. Other maintenance steps were still attempted.',
        'details': {}, 'created_at': datetime.now(timezone.utc).isoformat()}
    fd, temporary = tempfile.mkstemp(prefix='.maintenance-', dir=root)
    try:
        with os.fdopen(fd, 'w') as stream:
            json.dump(value, stream); stream.flush(); os.fsync(stream.fileno())
        os.chown(temporary, owner.pw_uid, owner.pw_gid)
        os.chmod(temporary, 0o640)
        os.replace(temporary, root / (identity + '.json'))
    finally:
        Path(temporary).unlink(missing_ok=True)


def offline_mode(run=subprocess.run):
    """True only when the portal confirms the Admin turned offline mode on."""
    try:
        result = run(['docker', 'exec', 'kotibot-users', 'python', 'manage.py', 'offline_mode', '--status'],
                     timeout=120, check=False, capture_output=True, text=True)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0 and result.stdout.strip() == 'on'


def read_object(path):
    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_FILE:
            return {}
        value = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def trusted(path):
    """Owned by root and not writable by group or others."""
    try:
        status = path.lstat()
    except OSError:
        return False
    return status.st_uid == 0 and not status.st_mode & 0o022


def integer(value, default, low, high):
    return min(max(value, low), high) if isinstance(value, int) and not isinstance(value, bool) else default


def discover(root):
    """Every runnable job in ``root``, in the order they run."""
    found = []
    for folder in sorted(root.iterdir()):
        run = folder / 'run'
        if not JOB_ID.match(folder.name) or folder.is_symlink() or not folder.is_dir():
            continue
        definition = read_object(folder / 'job.json')
        if not definition or run.is_symlink() or not run.is_file() or not os.access(run, os.X_OK):
            continue
        state = read_object(root / '.state' / (folder.name + '.json'))
        found.append({'id': folder.name, 'folder': folder, 'run': run,
            'name': str(definition.get('name') or folder.name)[:80],
            'order': integer(definition.get('order'), 100, 0, 9999),
            'timeout': integer(definition.get('timeout_seconds'), DEFAULT_TIMEOUT, 60, 86400),
            'enabled': state.get('enabled', True) is not False,
            'root': all(trusted(item) for item in (folder, run, folder / 'job.json'))})
    return sorted(found, key=lambda job: (job['order'], job['id']))


def write_record(runs, job_id, record):
    runs.mkdir(mode=0o755, parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix='.run-', dir=runs)
    try:
        with os.fdopen(fd, 'w') as stream:
            json.dump(record, stream, indent=2); stream.write('\n')
        os.chmod(temporary, 0o644)
        os.replace(temporary, runs / (job_id + '.json'))
    finally:
        Path(temporary).unlink(missing_ok=True)


def last_line(path):
    try:
        lines = path.read_text(errors='replace').strip().splitlines()
    except OSError:
        return ''
    return lines[-1][:300] if lines else ''


def run_job(job, runs, run=subprocess.run):
    """Run one job; True when it finished successfully."""
    record = {'started': datetime.now(timezone.utc).astimezone().isoformat(timespec='seconds'), 'finished': '',
              'result': 'running', 'summary': ''}
    write_record(runs, job['id'], record)
    log = runs / (job['id'] + '.log')
    command = [str(job['run'])] if job['root'] else ['runuser', '-u', USER, '--', str(job['run'])]
    summary = ''
    try:
        with log.open('wb') as stream:
            result = run(command, cwd=job['folder'], stdin=subprocess.DEVNULL, stdout=stream, stderr=subprocess.STDOUT,
                         env=ENVIRONMENT, timeout=job['timeout'], check=False)
        ok = result.returncode == 0
        summary = last_line(log) or ('Finished.' if ok else 'Failed with exit status ' + str(result.returncode) + '.')
    except subprocess.TimeoutExpired:
        ok, summary = False, 'Stopped after ' + str(job['timeout']) + ' seconds.'
    except OSError as error:
        ok, summary = False, 'Could not start: ' + type(error).__name__ + '.'
    try:
        if log.stat().st_size > MAX_LOG:
            log.write_bytes(log.read_bytes()[-MAX_LOG:])
    except OSError:
        pass
    record.update(finished=datetime.now(timezone.utc).astimezone().isoformat(timespec='seconds'),
                  result='ok' if ok else 'failed', summary=summary)
    write_record(runs, job['id'], record)
    return ok


@contextlib.contextmanager
def one_run_at_a_time(runs):
    """Only root can open the lock file, so the web container cannot hold it."""
    runs.mkdir(mode=0o755, parents=True, exist_ok=True)
    handle = os.open(runs / '.lock', os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(handle, fcntl.LOCK_EX)
        yield
    finally:
        os.close(handle)


def take_request(path):
    """Remove a request; True only for a plain one that was still there. Anything left would retrigger the unit."""
    try:
        path.unlink()
    except FileNotFoundError:
        return False
    except OSError:
        shutil.rmtree(path)
        return False
    return True


def run_requested(run=subprocess.run, publish=publish_failure, config_path=CONFIG, offline=offline_mode, jobs_root=None):
    """Run the jobs asked for from the Jobs window, paused or not."""
    root = Path(jobs_root or read_object(config_path).get('jobs_dir') or DEFAULT_JOBS)
    failed = False
    while True:
        waiting = sorted((root / '.state').glob('*.run'))
        if not waiting:
            return 1 if failed else 0
        # The request stays until the lock is ours, so the window shows it as queued behind the nightly run.
        with one_run_at_a_time(root / '.runs'):
            if not take_request(waiting[0]):
                continue
            job_id = waiting[0].name[:-len('.run')]
            if offline():
                print('Offline mode is on: ' + job_id + ' was not run.')
                continue
            job = next((job for job in discover(root) if job['id'] == job_id), None)
            if job is None:
                print('No runnable job called ' + job_id + '.')
                continue
            print(job['name'] + ': starting.')
            if not run_job(job, root / '.runs', run):
                failed = True
                publish(job['name'])


def main(run=subprocess.run, publish=publish_failure, config_path=CONFIG, offline=offline_mode, jobs_root=None):
    config = read_object(config_path)
    if offline():
        # Every nightly job needs the internet; offline mode pauses them silently.
        print('Offline mode is on: nightly internet jobs are paused.')
        return 0
    root = Path(jobs_root or config.get('jobs_dir') or DEFAULT_JOBS)
    try:
        jobs = discover(root)
    except OSError:
        print('The jobs folder cannot be read: ' + str(root))
        publish('jobs folder')
        return 1
    failed = False
    with one_run_at_a_time(root / '.runs'):
        for job in jobs:
            if not job['enabled']:
                print(job['name'] + ': paused, skipped.')
                continue
            print(job['name'] + ': starting.')
            if not run_job(job, root / '.runs', run):
                failed = True
                publish(job['name'])
    return 1 if failed else 0


def pending_folder(jobs_root, job_id):
    folder = Path(jobs_root) / '.pending' / job_id
    if not JOB_ID.match(job_id) or folder.is_symlink() or not folder.is_dir():
        raise SystemExit('No script waiting with that id. List them with: list-pending')
    for name in ('run', 'job.json'):
        part = folder / name
        if part.is_symlink() or not part.is_file() or part.stat().st_size > 64 * 1024:
            raise SystemExit('The waiting folder is not a plain run and job.json: not approving it.')
    return folder


def list_pending(jobs_root=None, out=print):
    root = Path(jobs_root or DEFAULT_JOBS)
    folder = root / '.pending'
    rows = sorted(e.name for e in folder.iterdir() if JOB_ID.match(e.name) and e.is_dir()) if folder.is_dir() else []
    for job_id in rows:
        definition = read_object(folder / job_id / 'job.json')
        out('%s  %s' % (job_id, definition.get('name', '')))
    if not rows:
        out('No scripts are waiting.')
    return rows


def approve(job_id, jobs_root=None, ask=input, out=print):
    """Show a waiting script, then move it into the jobs folder when the owner types its id.

    It keeps the web user's owner, so `trusted()` is false and the nightly run uses `snx`, never root.
    """
    root = Path(jobs_root or DEFAULT_JOBS)
    folder = pending_folder(root, job_id)
    script = (folder / 'run').read_bytes()
    definition = read_object(folder / 'job.json')
    out('Name: %s' % definition.get('name', ''))
    out('Description: %s' % definition.get('description', ''))
    out('Runs nightly as %s, after the built-in jobs (order %s). sha256 %s' % (
        USER, definition.get('order', 100), hashlib.sha256(script).hexdigest()))
    out('----- script -----')
    out(script.decode('utf-8', 'replace'))
    out('------------------')
    if (root / job_id).exists():
        raise SystemExit('A job named %s already exists; remove it first.' % job_id)
    if ask('Type %s to approve it: ' % job_id).strip() != job_id:
        out('Not approved. Nothing changed.')
        return False
    uid = pwd.getpwnam(USER).pw_uid
    gid = pwd.getpwnam(USER).pw_gid
    for part in (folder, folder / 'run', folder / 'job.json'):
        os.chown(part, uid, gid)
    os.chmod(folder, 0o755 & ~0o022)
    os.chmod(folder / 'run', 0o750)
    os.rename(folder, root / job_id)
    out('Approved. %s runs from tonight.' % job_id)
    return True


def reject(job_id, jobs_root=None, out=print):
    shutil.rmtree(pending_folder(Path(jobs_root or DEFAULT_JOBS), job_id))
    out('Removed the waiting script %s.' % job_id)


if __name__ == '__main__':
    import sys
    arguments = sys.argv[1:]
    if not arguments:
        raise SystemExit(main())
    if os.geteuid() != 0:
        raise SystemExit('Run this with sudo.')
    if arguments == ['run-requested']:
        raise SystemExit(run_requested())
    elif arguments == ['list-pending']:
        list_pending()
    elif len(arguments) == 2 and arguments[0] == 'approve':
        approve(arguments[1])
    elif len(arguments) == 2 and arguments[0] == 'reject':
        reject(arguments[1])
    else:
        raise SystemExit('Usage: maintenance.py [list-pending | approve <id> | reject <id>]')
