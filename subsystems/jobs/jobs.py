"""KotiBot's scheduled jobs, shown in Settings, System: the list, pause and resume, and submitting a script.

Each job keeps a folder under the directory named by ``KOTIBOT_JOBS_DIR``:

``job.json``       name, description and a human-readable schedule.

Beside the job folders, the nightly runner (``subsystems/jobs/maintenance.py``) keeps two hidden folders:
``.state/<id>.json`` (``{"enabled": false}`` when a job is paused) and ``.runs/<id>.json`` (started,
finished, result and a short summary of the last run). A ``last-run.json`` inside a job folder is still read
when ``.runs`` has nothing for that job.

Run now leaves an empty ``.state/<id>.run`` for the host to pick up. It is offered only when the installer has left
``.runs/run-now-ready``, which says the host is watching.

Controls (pause, resume, submit) work only when the matching hidden folder is mounted read-write into the
container: `.state` for pause, resume and Run now, `.pending` for submitted scripts. Otherwise they are reported as
off and refused. Nothing here starts a job itself or touches the machine's timers.

A submitted script is only stored in `.pending/<id>/` and never runs from there. It becomes a nightly job when the
owner approves it on the Pi (`sudo python3 /srv/pi-server/users/maintenance.py approve <id>`), which shows the script
first. The web page therefore cannot put code on the host by itself, and an approved job runs as the unprivileged
`snx` user, never as root. A missing directory means the list is unavailable; a missing or malformed file hides that
field, never the rest of the list.

The Internet jobs switch that Settings, Network already owns is reported beside
the list so both read from the same place.
"""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import tempfile
import time
from pathlib import Path

from flask import jsonify, request

from subsystems.network import site_settings


LOGGER = logging.getLogger(__name__)

PATH_ENVIRONMENT = "KOTIBOT_JOBS_DIR"
ROUTE = "/api/jobs"

RESULTS = ("ok", "failed", "running")
MAX_JOBS = 64
MAX_FILE_BYTES = 16 * 1024
MAX_TEXT = 300
JOB_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
MAX_SCRIPT_BYTES = 64 * 1024
MAX_PENDING = 16
SHEBANG = re.compile(r"^#!(?:/bin/(?:ba)?sh|/usr/bin/env (?:ba)?sh|/usr/bin/env python3|/usr/bin/python3)[ \t]*$")


def _text(value, limit=MAX_TEXT):
    return value.strip()[:limit] if isinstance(value, str) else ""


def _read_object(path):
    """Return the JSON object in ``path``, or {} for anything unusable."""
    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_FILE_BYTES:
            return {}

        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}

    return value if isinstance(value, dict) else {}


def request_file(root, job_id):
    return Path(root) / ".state" / (job_id + ".run")


def describe_job(folder):
    definition = _read_object(folder / "job.json")
    runs = folder.parent / ".runs" / (folder.name + ".json")
    last = _read_object(runs) or _read_object(folder / "last-run.json")
    state = _read_object(folder.parent / ".state" / (folder.name + ".json"))
    result = last.get("result")

    return {
        "id": folder.name,
        "name": _text(definition.get("name"), 80) or folder.name,
        "description": _text(definition.get("description")),
        "schedule": _text(definition.get("schedule"), 120),
        "enabled": state.get("enabled", True) is not False,
        "requested": os.path.lexists(request_file(folder.parent, folder.name)),
        "last_run": {
            "started": _text(last.get("started"), 40),
            "finished": _text(last.get("finished"), 40),
            "result": result if result in RESULTS else "unknown",
            "summary": _text(last.get("summary")),
        },
    }


def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:64].strip("-")


def writable(folder):
    return folder.is_dir() and not folder.is_symlink() and os.access(folder, os.W_OK | os.X_OK)


def controls(root):
    root = Path(root)
    pause = writable(root / ".state")
    return {
        "pause": pause,
        "submit": writable(root / ".pending"),
        "run": pause and (root / ".runs" / "run-now-ready").is_file(),
    }


def pending_jobs(root):
    folder = Path(root) / ".pending"
    try:
        entries = sorted(e for e in folder.iterdir() if JOB_ID.match(e.name) and e.is_dir() and not e.is_symlink())
    except OSError:
        return []

    rows = []
    for entry in entries[:MAX_PENDING]:
        definition = _read_object(entry / "job.json")
        rows.append({
            "id": entry.name,
            "name": _text(definition.get("name"), 80) or entry.name,
            "description": _text(definition.get("description")),
        })
    return rows


def set_enabled(root, job_id, enabled):
    """Pause or resume a job by writing its `.state` file; the nightly runner reads it."""
    root = Path(root)
    folder = root / job_id

    if not JOB_ID.match(job_id) or folder.is_symlink() or not folder.is_dir():
        raise LookupError("No such job.")

    if not controls(root)["pause"]:
        raise PermissionError("Pausing jobs is not set up on this machine.")

    target = root / ".state" / (job_id + ".json")
    handle, temporary = tempfile.mkstemp(dir=target.parent, prefix=".tmp-")

    try:
        with os.fdopen(handle, "w") as out:
            json.dump({"enabled": bool(enabled)}, out)
            out.write("\n")
        os.chmod(temporary, 0o644)
        os.replace(temporary, target)
    except OSError:
        if os.path.exists(temporary):
            os.remove(temporary)
        raise


def request_run(root, job_id):
    """Ask the host to run a job now. The empty file's name is all the host reads."""
    root = Path(root)
    folder = root / job_id

    if not JOB_ID.match(job_id) or folder.is_symlink() or not folder.is_dir():
        raise LookupError("No such job.")

    if not controls(root)["run"]:
        raise PermissionError("Run now is not set up on this machine.")

    try:
        os.close(os.open(request_file(root, job_id), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644))
    except FileExistsError:
        raise FileExistsError("That job is already waiting to run.") from None


def submit_script(root, name, description, script, now=time.time):
    """Store a script for approval. Returns the new job id. Raises ValueError (bad input), FileExistsError, PermissionError."""
    root = Path(root)

    if not controls(root)["submit"]:
        raise PermissionError("Adding scripts is not set up on this machine.")

    name = _text(name, 80)
    description = _text(description)
    job_id = slug(name)

    if not name or not JOB_ID.match(job_id):
        raise ValueError("Give the job a name with letters or numbers.")

    if not isinstance(script, str) or not script.strip() or "\x00" in script:
        raise ValueError("The script is empty or not text.")

    script = script.replace("\r\n", "\n")
    body = script.encode("utf-8")

    if len(body) > MAX_SCRIPT_BYTES:
        raise ValueError("The script is larger than 64 KB.")

    if not SHEBANG.match(script.split("\n", 1)[0]):
        raise ValueError("The first line must start the interpreter: #!/bin/sh, #!/bin/bash or #!/usr/bin/env python3.")

    if (root / job_id).exists() or (root / ".pending" / job_id).exists():
        raise FileExistsError("A job with that name already exists or is waiting.")

    if len(pending_jobs(root)) >= MAX_PENDING:
        raise PermissionError("Too many scripts are waiting for approval.")

    staging = Path(tempfile.mkdtemp(dir=root / ".pending", prefix=".tmp-"))

    try:
        (staging / "run").write_bytes(body if body.endswith(b"\n") else body + b"\n")
        os.chmod(staging / "run", 0o750)
        definition = {
            "name": name,
            "description": description,
            "schedule": "Nightly 02:00 America/New_York",
            "order": 100,
            "timeout_seconds": 3600,
            "submitted": int(now()),
        }
        (staging / "job.json").write_text(json.dumps(definition, indent=2) + "\n", encoding="utf-8")
        os.chmod(staging / "job.json", 0o640)
        os.rename(staging, root / ".pending" / job_id)
    except OSError:
        shutil.rmtree(staging, ignore_errors=True)
        raise

    return job_id


def discard_pending(root, job_id):
    folder = Path(root) / ".pending" / job_id

    if not controls(root)["submit"]:
        raise PermissionError("Adding scripts is not set up on this machine.")

    if not JOB_ID.match(job_id) or folder.is_symlink() or not folder.is_dir():
        raise LookupError("No such waiting script.")

    shutil.rmtree(folder)


def list_jobs(root):
    try:
        folders = sorted(
            entry for entry in Path(root).iterdir()
            if JOB_ID.match(entry.name) and entry.is_dir() and not entry.is_symlink()
        )
    except OSError:
        return None

    return [describe_job(folder) for folder in folders[:MAX_JOBS]]


def internet_jobs_state():
    path = os.environ.get(site_settings.PATH_ENVIRONMENT, "").strip()
    return site_settings.load(path)["jobs"] if path else "unknown"


def register_jobs_routes(app, context=None):
    context = context or {}

    def jobs_root():
        return context.get("path") or os.environ.get(PATH_ENVIRONMENT, "").strip()

    @app.route(ROUTE, methods=["GET"])
    def api_jobs_get():
        root = jobs_root()
        jobs = list_jobs(root) if root else None

        if jobs is None:
            return jsonify({"ok": True, "available": False})

        return jsonify({
            "ok": True,
            "available": True,
            "internet_jobs": internet_jobs_state(),
            "jobs": jobs,
            "controls": controls(root),
            "pending": pending_jobs(root),
        })

    def guarded(action):
        root = jobs_root()

        if not root:
            return jsonify({"ok": False, "error": "Jobs are not set up on this machine."}), 503

        try:
            return action(root)
        except LookupError as error:
            return jsonify({"ok": False, "error": str(error)}), 404
        except FileExistsError as error:
            return jsonify({"ok": False, "error": str(error)}), 409
        except PermissionError as error:
            return jsonify({"ok": False, "error": str(error)}), 403
        except ValueError as error:
            return jsonify({"ok": False, "error": str(error)}), 400
        except OSError:
            LOGGER.exception("Jobs control failed")
            return jsonify({"ok": False, "error": "The change could not be saved."}), 500

    def body():
        data = request.get_json(silent=True)
        return data if isinstance(data, dict) else {}

    @app.post(ROUTE + "/<job_id>/enabled")
    def api_jobs_enabled(job_id):
        def run(root):
            enabled = body().get("enabled")

            if not isinstance(enabled, bool):
                raise ValueError("enabled must be true or false.")

            set_enabled(root, job_id, enabled)
            return jsonify({"ok": True, "enabled": enabled})

        return guarded(run)

    @app.post(ROUTE + "/<job_id>/run")
    def api_jobs_run(job_id):
        def run(root):
            if internet_jobs_state() == "paused":
                raise PermissionError("Internet jobs are paused. Change this under Network.")

            request_run(root, job_id)
            return jsonify({"ok": True}), 202

        return guarded(run)

    @app.post(ROUTE + "/submit")
    def api_jobs_submit():
        def run(root):
            data = body()
            job_id = submit_script(root, data.get("name"), data.get("description"), data.get("script"))
            return jsonify({"ok": True, "id": job_id, "status": "waiting for approval on the Pi"}), 201

        return guarded(run)

    @app.post(ROUTE + "/pending/<job_id>/discard")
    def api_jobs_discard(job_id):
        def run(root):
            discard_pending(root, job_id)
            return jsonify({"ok": True})

        return guarded(run)
