"""Minimal, size-capped application log kept outside the system card.

When KOTIBOT_LOG_DIR is set, every log record goes to one small rotating file
under it (the container mounts an SSD folder there) and nothing is written to
stderr, so Docker's own log files stay empty. Without the variable the process
keeps Python's default behaviour.
"""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path

from server_core.private_paths import (
    PRIVATE_FILE_MODE,
    ensure_private_directory,
)

LOG_FILE_NAME = "kotibot.log"
MAX_LOG_BYTES = 512 * 1024
LOG_BACKUPS = 1
_HANDLER_MARK = "_kotibot_file_handler"


class _PrivateRotatingFileHandler(RotatingFileHandler):
    """Rotating file handler whose files are always private (0600)."""

    def _open(self):
        descriptor = os.open(
            self.baseFilename,
            os.O_WRONLY
            | os.O_CREAT
            | os.O_APPEND
            | getattr(os, "O_CLOEXEC", 0)
            | getattr(os, "O_NOFOLLOW", 0),
            PRIVATE_FILE_MODE,
        )

        return os.fdopen(
            descriptor,
            self.mode,
            encoding=self.encoding,
        )


def _level_from_environment() -> int:
    name = str(
        os.environ.get("KOTIBOT_LOG_LEVEL", "WARNING")
    ).strip().upper()
    level = logging.getLevelName(name)

    return level if isinstance(level, int) else logging.WARNING


def configure_app_logging(environment=None) -> Path | None:
    """Send all logging to the file under KOTIBOT_LOG_DIR; return its path.

    Returns None, and leaves logging untouched, when the variable is unset or
    the folder cannot be used. A missing disk must never stop the server.
    """
    environment = os.environ if environment is None else environment
    configured = str(environment.get("KOTIBOT_LOG_DIR", "")).strip()

    if not configured or not Path(configured).is_absolute():
        return None

    root = logging.getLogger()

    for handler in root.handlers:
        if getattr(handler, _HANDLER_MARK, False):
            return Path(handler.baseFilename)

    try:
        directory = Path(configured) / "app"
        ensure_private_directory(directory)
        handler = _PrivateRotatingFileHandler(
            directory / LOG_FILE_NAME,
            maxBytes=MAX_LOG_BYTES,
            backupCount=LOG_BACKUPS,
            encoding="utf-8",
            delay=True,
        )
    except OSError:
        return None

    setattr(handler, _HANDLER_MARK, True)
    handler.setFormatter(
        logging.Formatter(
            "%(asctime)s %(levelname)s %(name)s: %(message)s"
        )
    )

    # Drop the console handlers (Flask's and waitress's default stderr
    # handlers) so the container's own log stays empty.
    for existing in list(root.handlers):
        if isinstance(existing, logging.StreamHandler) and not isinstance(
            existing, logging.FileHandler
        ):
            root.removeHandler(existing)

    root.addHandler(handler)
    root.setLevel(_level_from_environment())

    return Path(handler.baseFilename)
