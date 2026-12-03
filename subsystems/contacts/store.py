"""Each account's contacts and the app passwords its devices sync with.

One SQLite file. It is written only when a contact or a device password changes
(and at most once a day per device to note that it was used).
"""

from __future__ import annotations

import hashlib
import os
import secrets
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

from server_core.private_paths import ensure_private_directory

from . import vcard

CARD_COUNT_LIMIT = 20000
DEVICE_LIMIT = 25
LABEL_LIMIT = 60
USED_WRITE_SECONDS = 86400
# No 0/1/l/o: the password is typed into a phone by hand.
ALPHABET = "abcdefghijkmnpqrstuvwxyz23456789"

SCHEMA = """
CREATE TABLE IF NOT EXISTS books (
    owner TEXT PRIMARY KEY,
    id TEXT NOT NULL,
    rev INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS cards (
    owner TEXT NOT NULL,
    name TEXT NOT NULL,
    uid TEXT NOT NULL,
    etag TEXT NOT NULL,
    data TEXT NOT NULL,
    deleted INTEGER NOT NULL DEFAULT 0,
    rev INTEGER NOT NULL,
    modified INTEGER NOT NULL,
    PRIMARY KEY (owner, name)
);
CREATE INDEX IF NOT EXISTS cards_rev ON cards (owner, rev);
CREATE INDEX IF NOT EXISTS cards_uid ON cards (owner, uid);
CREATE TABLE IF NOT EXISTS devices (
    id TEXT PRIMARY KEY,
    owner TEXT NOT NULL,
    label TEXT NOT NULL,
    secret TEXT NOT NULL UNIQUE,
    account_created INTEGER NOT NULL,
    created INTEGER NOT NULL,
    used INTEGER NOT NULL DEFAULT 0
);
"""


class Conflict(Exception):
    """Another card in the book already has this UID."""

    def __init__(self, name):
        super().__init__(name)
        self.name = name


class Precondition(Exception):
    """If-Match or If-None-Match did not hold."""


class Full(Exception):
    pass


def etag_for(data):
    return hashlib.sha256(data.encode("utf-8")).hexdigest()[:32]


def _secret_hash(password):
    plain = "".join(str(password or "").split()).replace("-", "").lower()
    return hashlib.sha256(plain.encode("utf-8")).hexdigest()


class ContactStore:
    def __init__(self, path):
        self.path = Path(path)
        self._ready = False

    @contextmanager
    def _connect(self, write=False):
        if not self._ready or not self.path.exists():
            ensure_private_directory(self.path.parent)
            descriptor = os.open(self.path, os.O_CREAT | os.O_WRONLY, 0o600)
            os.close(descriptor)
            os.chmod(self.path, 0o600)
            boot = sqlite3.connect(self.path, timeout=15)
            try:
                boot.executescript(SCHEMA)
                boot.commit()
            finally:
                boot.close()
            self._ready = True

        connection = sqlite3.connect(self.path, timeout=15, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        try:
            yield connection
            connection.execute("COMMIT")
        except BaseException:
            connection.execute("ROLLBACK")
            raise
        finally:
            connection.close()

    # Contacts

    def book(self, owner):
        with self._connect() as db:
            row = db.execute("SELECT id, rev FROM books WHERE owner = ?", (owner,)).fetchone()

        if row:
            return dict(row)

        with self._connect(write=True) as db:
            db.execute("INSERT OR IGNORE INTO books (owner, id) VALUES (?, ?)", (owner, secrets.token_hex(8)))
            return dict(db.execute("SELECT id, rev FROM books WHERE owner = ?", (owner,)).fetchone())

    def cards(self, owner):
        with self._connect() as db:
            rows = db.execute(
                "SELECT name, uid, etag, data, modified FROM cards WHERE owner = ? AND deleted = 0 ORDER BY name",
                (owner,),
            ).fetchall()
        return [dict(row) for row in rows]

    def card(self, owner, name):
        with self._connect() as db:
            row = db.execute(
                "SELECT name, uid, etag, data, modified FROM cards WHERE owner = ? AND name = ? AND deleted = 0",
                (owner, name),
            ).fetchone()
        return dict(row) if row else None

    def changes(self, owner, since):
        """Cards changed or deleted after revision `since`; `since` None means every live card."""
        with self._connect() as db:
            book = db.execute("SELECT id, rev FROM books WHERE owner = ?", (owner,)).fetchone()
            rows = db.execute(
                "SELECT name, uid, etag, data, modified, deleted FROM cards WHERE owner = ? AND rev > ? ORDER BY rev",
                (owner, -1 if since is None else since),
            ).fetchall()
        return dict(book), [dict(row) for row in rows if since is not None or not row["deleted"]]

    def _next_revision(self, db, owner):
        db.execute("INSERT OR IGNORE INTO books (owner, id) VALUES (?, ?)", (owner, secrets.token_hex(8)))
        db.execute("UPDATE books SET rev = rev + 1 WHERE owner = ?", (owner,))
        return db.execute("SELECT rev FROM books WHERE owner = ?", (owner,)).fetchone()["rev"]

    def _put(self, db, owner, name, data, uid, if_match=None, if_none_match=False):
        current = db.execute(
            "SELECT etag, deleted FROM cards WHERE owner = ? AND name = ?", (owner, name)
        ).fetchone()
        live = current is not None and not current["deleted"]

        if (if_none_match and live) or (if_match is not None and (not live or current["etag"] not in if_match)):
            raise Precondition()

        other = db.execute(
            "SELECT name FROM cards WHERE owner = ? AND uid = ? AND deleted = 0 AND name != ?", (owner, uid, name)
        ).fetchone()

        if other:
            raise Conflict(other["name"])

        etag = etag_for(data)

        if live and current["etag"] == etag:
            return etag, False

        if not live:
            count = db.execute("SELECT COUNT(*) FROM cards WHERE owner = ? AND deleted = 0", (owner,)).fetchone()[0]

            if count >= CARD_COUNT_LIMIT:
                raise Full()

        db.execute(
            "INSERT OR REPLACE INTO cards (owner, name, uid, etag, data, deleted, rev, modified)"
            " VALUES (?, ?, ?, ?, ?, 0, ?, ?)",
            (owner, name, uid, etag, data, self._next_revision(db, owner), int(time.time())),
        )
        return etag, not live

    def put(self, owner, name, data, uid, if_match=None, if_none_match=False):
        """Return (etag, created)."""
        with self._connect(write=True) as db:
            return self._put(db, owner, name, data, uid, if_match, if_none_match)

    def delete(self, owner, name, if_match=None):
        with self._connect(write=True) as db:
            current = db.execute(
                "SELECT etag FROM cards WHERE owner = ? AND name = ? AND deleted = 0", (owner, name)
            ).fetchone()

            if current is None:
                return False

            if if_match is not None and current["etag"] not in if_match:
                raise Precondition()

            db.execute(
                "UPDATE cards SET deleted = 1, data = '', rev = ?, modified = ? WHERE owner = ? AND name = ?",
                (self._next_revision(db, owner), int(time.time()), owner, name),
            )
            return True

    def import_cards(self, owner, texts):
        """Add exported cards; a UID already in the book is left alone. Returns counts."""
        counts = {"added": 0, "present": 0, "rejected": 0}

        with self._connect(write=True) as db:
            for text in texts:
                for card in vcard.split(text):
                    card = vcard.with_uid(card)

                    try:
                        uid = vcard.check(card, versions=("2.1", "3.0", "4.0"))
                    except vcard.CardError:
                        counts["rejected"] += 1
                        continue

                    if db.execute(
                        "SELECT 1 FROM cards WHERE owner = ? AND uid = ? AND deleted = 0", (owner, uid)
                    ).fetchone():
                        counts["present"] += 1
                        continue

                    name = hashlib.sha256(uid.encode("utf-8")).hexdigest()[:32] + ".vcf"
                    self._put(db, owner, name, card, uid)
                    counts["added"] += 1

        return counts

    # Device passwords

    def add_device(self, owner, label, account_created):
        """Return (record, password). The password is shown once and only its hash is kept."""
        label = " ".join(str(label or "").split())[:LABEL_LIMIT]

        if not label or not label.isprintable():
            raise ValueError("a device name is required")

        password = "-".join("".join(secrets.choice(ALPHABET) for _ in range(4)) for _ in range(5))
        record = {"id": secrets.token_hex(8), "label": label, "created": int(time.time()), "used": 0}

        with self._connect(write=True) as db:
            if db.execute("SELECT COUNT(*) FROM devices WHERE owner = ?", (owner,)).fetchone()[0] >= DEVICE_LIMIT:
                raise Full()

            db.execute(
                "INSERT INTO devices (id, owner, label, secret, account_created, created) VALUES (?, ?, ?, ?, ?, ?)",
                (record["id"], owner, label, _secret_hash(password), int(account_created), record["created"]),
            )

        return record, password

    def devices(self, owner, account_created):
        with self._connect() as db:
            rows = db.execute(
                "SELECT id, label, created, used FROM devices WHERE owner = ? AND account_created = ? ORDER BY created",
                (owner, int(account_created)),
            ).fetchall()
        return [dict(row) for row in rows]

    def remove_device(self, owner, device_id):
        with self._connect(write=True) as db:
            return db.execute("DELETE FROM devices WHERE owner = ? AND id = ?", (owner, device_id)).rowcount > 0

    def check_device(self, owner, password, account_created):
        with self._connect() as db:
            row = db.execute(
                "SELECT id, used FROM devices WHERE secret = ? AND owner = ? AND account_created = ?",
                (_secret_hash(password), owner, int(account_created)),
            ).fetchone()

        if not row:
            return False

        now = int(time.time())

        if now - row["used"] >= USED_WRITE_SECONDS:
            with self._connect(write=True) as db:
                db.execute("UPDATE devices SET used = ? WHERE id = ?", (now, row["id"]))

        return True
