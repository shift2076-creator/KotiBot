"""Invitations: a person joins with a 6-character code (or its QR) that an Admin made on Add User.

One SQLite file under KotiBot's data folder. The code itself is never stored, only a keyed digest, and a
sealed copy of the shared logins is kept only until the person joins or the invitation runs out.
"""
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import string
import time
import unicodedata
from contextlib import contextmanager
from pathlib import Path

from .errors import AccountError
from .services import normalize_access

CODE_LENGTH = 6
LIFE_SECONDS = 30 * 60
ATTEMPT_LIMIT = 12
ATTEMPT_WINDOW = 30 * 60
NAME_LIMIT = 80

SCHEMA = """
CREATE TABLE IF NOT EXISTS invitations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    digest TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    role TEXT NOT NULL,
    services TEXT NOT NULL,
    created_by TEXT NOT NULL DEFAULT '',
    expires_at REAL NOT NULL,
    used_at REAL,
    shared_sealed TEXT NOT NULL DEFAULT '',
    shared_keys TEXT,
    shared_secret TEXT NOT NULL DEFAULT '',
    email TEXT NOT NULL DEFAULT '',
    progress TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS attempts (scope TEXT NOT NULL, at REAL NOT NULL);
CREATE INDEX IF NOT EXISTS attempts_scope ON attempts (scope, at);
"""
_state = {'folder': None, 'secret': None}


def configure(folder):
    """Where the invitation file and its digest key live. Both are private to the KotiBot user."""
    path = Path(folder)
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    _state['folder'] = path
    key = path / 'invitation.key'
    try:
        handle = os.open(key, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    except FileExistsError:
        pass
    else:
        with os.fdopen(handle, 'w') as stream:
            stream.write(secrets.token_hex(32) + '\n')
    _state['secret'] = key.read_text(encoding='utf-8').strip().encode()


def derived_secret(label):
    """A secret for another signed value, derived from this server's invitation key."""
    import hashlib
    return hashlib.sha256(label.encode() + b':' + _state['secret']).hexdigest()


@contextmanager
def _db():
    if _state['folder'] is None:
        raise RuntimeError('Invitations are not configured.')
    connection = sqlite3.connect(_state['folder'] / 'people.db', timeout=15, isolation_level=None)
    connection.row_factory = sqlite3.Row
    try:
        connection.execute('PRAGMA journal_mode=WAL')
        connection.executescript(SCHEMA)
        yield connection
    finally:
        connection.close()


def _row(row):
    if row is None:
        return None
    found = dict(row)
    found['services'] = json.loads(found['services'])
    found['progress'] = json.loads(found['progress'])
    found['shared_keys'] = json.loads(found['shared_keys']) if found['shared_keys'] is not None else None
    return found


def clean_code(code):
    """A code as typed: spaces and hyphens (the page shows it as 3 + 3) are ignored."""
    return re.sub(r'[\s-]', '', str(code))


def _well_formed(code):
    return bool(re.fullmatch('[A-Za-z0-9]{%d}' % CODE_LENGTH, code, flags=re.ASCII))


def code_digest(code):
    return hmac.new(_state['secret'], clean_code(code).upper().encode(), hashlib.sha256).hexdigest()


def _forget_expired_keys(db):
    db.execute("UPDATE invitations SET shared_sealed='', shared_secret='' WHERE expires_at <= ? AND shared_secret != ''",
               (time.time(),))


def issue(name, role, services, issuer='', email=''):
    """(invitation, code). The code is shown once and never kept."""
    name = name.strip()
    # Control (Cc) and format (Cf) characters can hide or disguise a name on screen.
    if not name or len(name) > NAME_LIMIT or any(unicodedata.category(c) in ('Cc', 'Cf') for c in name):
        raise AccountError('Enter a name of 1–80 characters.')
    if role not in ('admin', 'user'):
        raise AccountError('Choose Admin or User.')
    services = normalize_access(services)
    if services.get('passwords') == 'isolated' and len(name) > 50:
        raise AccountError('Password Manager names must be 50 characters or fewer.')
    with _db() as db:
        _forget_expired_keys(db)
        for _ in range(100):
            code = ''.join(secrets.choice(string.ascii_uppercase + string.digits) for _ in range(CODE_LENGTH))
            try:
                cursor = db.execute(
                    'INSERT INTO invitations (digest, name, role, services, created_by, expires_at, email) '
                    'VALUES (?,?,?,?,?,?,?)',
                    (code_digest(code), name, role, json.dumps(services), issuer, time.time() + LIFE_SECONDS, email))
            except sqlite3.IntegrityError:
                continue
            return _row(db.execute('SELECT * FROM invitations WHERE id=?', (cursor.lastrowid,)).fetchone()), code
    raise AccountError('Could not issue a code. Try again.')


def attach(invitation_id, *, shared_keys, sealed, secret):
    """Keep the sealed shared logins, and the key that opens them, with an open invitation."""
    with _db() as db:
        db.execute('UPDATE invitations SET shared_keys=?, shared_sealed=?, shared_secret=? WHERE id=?',
                   (json.dumps(shared_keys), sealed, secret, invitation_id))


def find_valid(code):
    code = clean_code(code)
    if not _well_formed(code):
        raise AccountError('Invalid or expired invitation code.')
    with _db() as db:
        found = db.execute('SELECT * FROM invitations WHERE digest=? AND used_at IS NULL AND expires_at > ?',
                           (code_digest(code), time.time())).fetchone()
    if found is None:
        raise AccountError('Invalid or expired invitation code.')
    return _row(found)


def cancel(code):
    """End an open invitation now. Its shared-login key goes with it."""
    code = clean_code(code)
    if not _well_formed(code):
        raise AccountError('That invitation is no longer open.')
    now = time.time()
    with _db() as db:
        done = db.execute("UPDATE invitations SET expires_at=?, shared_sealed='', shared_secret='' "
                          'WHERE digest=? AND used_at IS NULL AND expires_at > ?', (now, code_digest(code), now)).rowcount
    if not done:
        raise AccountError('That invitation is no longer open.')


def claim(invitation_id):
    """Take the single use. False when someone else already has."""
    with _db() as db:
        return bool(db.execute('UPDATE invitations SET used_at=? WHERE id=? AND used_at IS NULL',
                               (time.time(), invitation_id)).rowcount)


def release(invitation_id):
    """Give the invitation back after a failed join so the person can try again. Only failures stay visible."""
    with _db() as db:
        found = db.execute('SELECT progress FROM invitations WHERE id=?', (invitation_id,)).fetchone()
        kept = {key: state for key, state in json.loads(found['progress']).items() if state == 'failed'} if found else {}
        db.execute('UPDATE invitations SET used_at=NULL, progress=? WHERE id=?', (json.dumps(kept), invitation_id))


def finish(invitation_id):
    """The shared logins have been copied; the invitation no longer needs their key."""
    with _db() as db:
        db.execute("UPDATE invitations SET shared_sealed='', shared_secret='' WHERE id=?", (invitation_id,))


def record_progress(invitation_id, key, state):
    """Remember how far one service account got, for the Admin's invitation screen."""
    with _db() as db:
        db.execute('BEGIN IMMEDIATE')
        try:
            found = db.execute('SELECT progress FROM invitations WHERE id=?', (invitation_id,)).fetchone()
            progress = {**json.loads(found['progress']), key: state}
            db.execute('UPDATE invitations SET progress=? WHERE id=?', (json.dumps(progress), invitation_id))
            db.execute('COMMIT')
        except Exception:
            db.execute('ROLLBACK')
            raise


def status(code, is_open=lambda key: False):
    """Where an invitation stands (open, joined or ended) and each service account's state."""
    code = clean_code(code)
    if not _well_formed(code):
        raise AccountError('That invitation is not known.')
    with _db() as db:
        found = _row(db.execute('SELECT * FROM invitations WHERE digest=?', (code_digest(code),)).fetchone())
    if found is None:
        raise AccountError('That invitation is not known.')
    wanted = [key for key, mode in found['services'].items() if mode != 'none' and not is_open(key)]
    wanted.sort(key=lambda key: key == 'passwords')
    services = {key: found['progress'].get(key, 'waiting') for key in wanted}
    state = 'joined' if found['used_at'] else 'ended' if found['expires_at'] <= time.time() else 'open'
    return {'state': state, 'services': services}


def rate_limit(ip, action):
    """False once one device has tried too often. Per device only: a shared cap would lock everyone out."""
    scope = hmac.new(_state['secret'], f'{action}:{ip}'.encode(), hashlib.sha256).hexdigest()
    now = time.time()
    with _db() as db:
        db.execute('BEGIN IMMEDIATE')
        try:
            db.execute('DELETE FROM attempts WHERE at < ?', (now - ATTEMPT_WINDOW,))
            used = db.execute('SELECT COUNT(*) FROM attempts WHERE scope=? AND at >= ?', (scope, now - ATTEMPT_WINDOW)).fetchone()[0]
            if used >= ATTEMPT_LIMIT:
                db.execute('COMMIT')
                return False
            db.execute('INSERT INTO attempts (scope, at) VALUES (?,?)', (scope, now))
            db.execute('COMMIT')
        except Exception:
            db.execute('ROLLBACK')
            raise
    return True
