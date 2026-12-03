"""Radicale access: one shared login, or a login of the person's own.

Radicale authenticates against the htpasswd file in its config folder, and its rights keep
each login to its own calendars and address books. The shared entry is added to that file by
the admin, and its password lives in the admin's vault. For an individual login this adapter
adds one bcrypt line named after the person. It never changes another line or the rights file.
"""
import fcntl
import os

import bcrypt
from django.core.exceptions import ValidationError

from .native_http import CreatedAccount


def _login_name(line):
    return line.partition(':')[0].strip().casefold()


def _is_bcrypt(line):
    return line.partition(':')[2].startswith(('$2a$', '$2b$', '$2y$'))


class RadicaleAdapter:
    def __init__(self, users_file):
        if not isinstance(users_file, str) or not users_file.startswith('/'):
            raise ValueError('The Radicale users file must be an absolute path.')
        self.users_file = users_file

    @property
    def modes(self):
        # Individual needs a login file the portal can write and that already holds bcrypt
        # entries only, so a new line is read the same way as the others.
        try:
            lines = self._read()
        except (OSError, ValidationError):
            return ('shared',)
        if lines and all(map(_is_bcrypt, lines)) and os.access(self.users_file, os.W_OK):
            return ('shared', 'isolated')
        return ('shared',)

    def credential_username(self, user):
        return user.email.strip().lower()

    def list_accounts(self):
        # Login names only: the password hash on each line is never returned.
        return [_login_name(line) for line in self._read()]

    def _read(self):
        try:
            with open(self.users_file, encoding='utf-8') as handle:
                return [line for line in handle.read().splitlines()
                        if line.strip() and not line.startswith('#')]
        except FileNotFoundError:
            raise ValidationError('The Radicale login file is missing. An admin must restore it.')

    def _edit(self, change):
        # Rewritten in place so the file keeps the owner and permissions Radicale reads it with.
        with open(self.users_file, 'r+', encoding='utf-8') as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            text = change(handle.read())
            handle.seek(0)
            handle.write(text)
            handle.truncate()
            handle.flush()
            os.fsync(handle.fileno())

    def provision(self, *, user, password, mode):
        if mode not in self.modes:
            raise ValidationError('Calendar and contacts does not support that access mode.')
        if mode == 'shared':
            # One shared login serves everyone; the vault copy supplies it, so no entry is written.
            return None
        name = self.credential_username(user)
        if not name or ':' in name or not name.isprintable():
            raise ValidationError('That email cannot be used as a calendar login.')
        secret = password.encode()
        if len(secret) > 72:
            raise ValidationError('Calendar and contacts passwords are limited to 72 bytes.')
        entry = name + ':' + bcrypt.hashpw(secret, bcrypt.gensalt()).decode()

        def add(text):
            if name in (_login_name(line) for line in text.splitlines()):
                # Never adopt or overwrite a login that already exists.
                raise ValidationError('A calendar login with that email already exists.')
            if text and not text.endswith('\n'):
                text += '\n'
            return text + entry + '\n'

        def remove():
            self._edit(lambda text: ''.join(
                line for line in text.splitlines(keepends=True) if line.rstrip('\r\n') != entry))

        self._edit(add)
        return CreatedAccount('radicale', name, remove)
