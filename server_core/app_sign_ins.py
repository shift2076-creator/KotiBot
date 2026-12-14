"""The app sign-ins each person connects in KotiBot, for the Home page cards.

Kept in one private file under the protected state folder. An entry made here wins over the same person's
entry in the older per-app credential file, which is still read. Nothing here is ever sent to a browser
except the user name.
"""
import json
import os
from pathlib import Path
import tempfile
from threading import Lock

from server_core.credentials import read_text_credential

_lock = Lock()
_path = None


def configure(path):
    global _path
    _path = Path(path) if path else None


def _load():
    if _path is None:
        return {}
    try:
        data = json.loads(_path.read_text(encoding='utf-8'))
    except (FileNotFoundError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _save(data):
    _path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=_path.parent, prefix='.sign-ins-')
    try:
        with os.fdopen(handle, 'w', encoding='utf-8') as stream:
            json.dump(data, stream)
        os.replace(temporary, _path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def read(credential):
    """The text of an accounts credential with the connected sign-ins laid over it."""
    with _lock:
        own = _load().get(credential) or {}
    text = read_text_credential(credential)
    if not own:
        return text
    try:
        older = json.loads(text or '{}')
    except ValueError:
        older = {}
    older = {str(k).strip().lower(): v for k, v in older.items()} if isinstance(older, dict) else {}
    return json.dumps({**older, **own})


def connected(credential, email):
    """This person's entry made here, or None."""
    with _lock:
        return (_load().get(credential) or {}).get(email)


def store(credential, email, entry):
    """Save one person's sign-in; None removes it."""
    if _path is None:
        raise RuntimeError('app sign-ins are not configured')
    with _lock:
        data = _load()
        people = dict(data.get(credential) or {})
        if entry is None:
            people.pop(email, None)
        else:
            people[email] = entry
        data[credential] = people
        _save(data)


def forget(email):
    """Drop everything a removed person connected, so a later account with the same email starts empty."""
    if _path is None:
        return
    with _lock:
        data = _load()
        if any(email in people for people in data.values()):
            _save({name: {k: v for k, v in people.items() if k != email} for name, people in data.items()})
