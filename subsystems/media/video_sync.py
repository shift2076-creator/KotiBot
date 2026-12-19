"""Videos sync API: lets one helper on another computer mirror a KotiBot video folder, file by file.

The helper (not the browser) calls these routes. Each request is signed with the device key issued for the device
ID ``video-sync`` (``DEVICE_SIGNED_PREFIXES`` in ``security_routes``), and every handler refuses any other device.
Nothing here takes a path from the caller beyond a name relative to a folder the library already lists; the name
is validated, symlinks are refused, and a file is only ever read, written or moved inside that folder.

Files are compared one by one (size and modified time), so a changed metadata sidecar (``.nfo``, a poster) moves
alone and the film beside it is not sent again. A film is add-only: an upload never replaces one. A sidecar may
be replaced. A file removed on the other side is moved into the folder's ``.kotibot-trash`` folder, which Jellyfin
is told to ignore, never deleted.
"""

from __future__ import annotations

import logging
import os
import secrets
import shutil
import stat
import time
from pathlib import Path
from threading import Lock

from flask import g, jsonify, request, send_file

from subsystems.media.video_library import CHUNK_BYTES, VIDEO_SUFFIXES, VideoError

LOGGER = logging.getLogger(__name__)

SYNC_DEVICE_ID = "video-sync"
SIDECAR_SUFFIXES = (".nfo", ".jpg", ".jpeg", ".png", ".webp", ".srt", ".ass", ".ssa", ".sub", ".vtt")
TRASH_FOLDER = ".kotibot-trash"
PART_PREFIX = ".kotibot-sync-"
MAX_DEPTH = 3
MAX_NAME_BYTES = 200
MAX_FILES = 20000
MAX_SIDECAR_BYTES = 32 * 1024 * 1024
MAX_UPLOADS = 2
STALE_PART_SECONDS = 24 * 60 * 60
LATEST_MTIME = 4102444800  # 2100-01-01


def sync_kind(name):
    """'film', 'sidecar', or '' for a file the sync does not carry."""
    suffix = Path(name).suffix.lower()

    if suffix in VIDEO_SUFFIXES:
        return "film"

    return "sidecar" if suffix in SIDECAR_SUFFIXES else ""


def clean_relative(value):
    """A folder-relative path with safe parts and a carried file type, or '' when it cannot be used."""
    if not isinstance(value, str) or not value or value.startswith("/") or "\\" in value:
        return ""

    parts = value.split("/")

    if len(parts) > MAX_DEPTH:
        return ""

    for part in parts:
        if (
            part in ("", ".", "..") or part.startswith(".") or part != part.strip()
            or len(part.encode("utf-8")) > MAX_NAME_BYTES or not all(ch.isprintable() for ch in part)
        ):
            return ""

    return value if sync_kind(parts[-1]) else ""


class VideoSync:
    def __init__(self, library, *, reserve=None):
        self.library = library
        self.reserve = library.reserve if reserve is None else reserve
        self._lock = Lock()
        self._uploads = {}
        self.last_seen = 0

    # -- paths --------------------------------------------------------------

    def _root(self, folder_id):
        return self.library._folder(str(folder_id or ""))["path"]

    @staticmethod
    def _inside(root, path):
        """True when path really lies under root: no symlink anywhere along it."""
        try:
            return path.resolve() == root.resolve() / path.relative_to(root)
        except (OSError, ValueError):
            return False

    def _target(self, folder_id, relative):
        relative = clean_relative(relative)

        if not relative:
            raise VideoError("path_invalid")

        root = self._root(folder_id)
        target = root / relative

        if not self._inside(root, target):
            raise VideoError("path_invalid")

        return root, relative, target

    # -- reading ------------------------------------------------------------

    def folders(self):
        return {"folders": [{"id": item["id"], "name": item["name"]} for item in self.library.folders()]}

    def manifest(self, folder_id):
        """Every carried file under the folder: path, size, whole-second modified time, kind."""
        root = self._root(folder_id)
        files = []

        for folder, folders, names in os.walk(root, followlinks=False):
            folders[:] = [name for name in folders if not name.startswith(".")]

            for name in names:
                path = Path(folder) / name
                relative = clean_relative(path.relative_to(root).as_posix())

                if not relative:
                    continue

                try:
                    info = path.lstat()
                except OSError:
                    continue

                if not stat.S_ISREG(info.st_mode) or not info.st_size:
                    continue

                files.append({"path": relative, "size": info.st_size, "mtime": int(info.st_mtime),
                              "kind": sync_kind(name)})

                if len(files) > MAX_FILES:
                    raise VideoError("too_many_files", 413)

        files.sort(key=lambda item: item["path"])
        return {"files": files}

    def file_for_download(self, folder_id, relative):
        _, _, target = self._target(folder_id, relative)

        try:
            if not stat.S_ISREG(target.lstat().st_mode):
                raise OSError
        except OSError:
            raise VideoError("file_not_found", 404) from None

        return target

    # -- writing ------------------------------------------------------------

    def start_upload(self, folder_id, relative, size, mtime):
        root, relative, target = self._target(folder_id, relative)
        kind = sync_kind(relative)

        if not isinstance(size, int) or isinstance(size, bool) or size <= 0:
            raise VideoError("file_empty")

        if kind == "sidecar" and size > MAX_SIDECAR_BYTES:
            raise VideoError("file_too_large", 413)

        if not isinstance(mtime, int) or isinstance(mtime, bool) or not 0 <= mtime <= LATEST_MTIME:
            raise VideoError("mtime_invalid")

        with self._lock:
            self._drop_stale_parts(root)

            if kind == "film" and target.exists():
                raise VideoError("file_exists", 409)

            if any(item["target"] == target for item in self._uploads.values()):
                raise VideoError("file_exists", 409)

            if len(self._uploads) >= MAX_UPLOADS:
                raise VideoError("too_many_uploads", 429)

            pending = sum(item["size"] - item["received"] for item in self._uploads.values())

            if shutil.disk_usage(root).free - pending - size < self.reserve:
                raise VideoError("not_enough_space", 507)

            upload_id = secrets.token_hex(16)
            part = root / f"{PART_PREFIX}{upload_id}.part"

            try:
                os.close(os.open(part, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644))
            except OSError:
                raise VideoError("folder_not_writable", 500) from None

            self._uploads[upload_id] = {
                "part": part, "target": target, "kind": kind, "size": size, "mtime": mtime, "received": 0,
                "touched": time.time(),
            }

        return {"id": upload_id, "chunk": CHUNK_BYTES}

    def add_chunk(self, upload_id, offset, data):
        with self._lock:
            item = self._uploads.get(upload_id)

            if item is None:
                raise VideoError("upload_not_found", 404)

            if offset != item["received"]:
                raise VideoError("wrong_offset", 409)

            if not data or len(data) > CHUNK_BYTES or offset + len(data) > item["size"]:
                raise VideoError("bad_chunk")

            try:
                with open(item["part"], "r+b") as stream:
                    stream.seek(offset)
                    stream.write(data)
            except OSError:
                self._uploads.pop(upload_id, None)
                item["part"].unlink(missing_ok=True)
                raise VideoError("write_failed", 500) from None

            item["received"] += len(data)
            item["touched"] = time.time()

            if item["received"] < item["size"]:
                return {"received": item["received"], "done": False}

            self._uploads.pop(upload_id, None)
            target = item["target"]
            replaced = target.exists()

            if item["kind"] == "film" and replaced:
                item["part"].unlink(missing_ok=True)
                raise VideoError("file_exists", 409)

            try:
                target.parent.mkdir(parents=True, exist_ok=True)
                os.chmod(item["part"], 0o644)
                os.utime(item["part"], (item["mtime"], item["mtime"]))
                os.replace(item["part"], target)
            except OSError:
                item["part"].unlink(missing_ok=True)
                raise VideoError("write_failed", 500) from None

        self.library.jellyfin.changed(self.library._remote_path(target), "Modified" if replaced else "Created")
        return {"received": item["received"], "done": True}

    def cancel_upload(self, upload_id):
        with self._lock:
            item = self._uploads.pop(upload_id, None)

        if item:
            item["part"].unlink(missing_ok=True)

    def trash(self, folder_id, relative):
        """Move one file into the folder's trash (never delete it) and drop its film folder if that is now empty."""
        root, relative, target = self._target(folder_id, relative)

        try:
            if not stat.S_ISREG(target.lstat().st_mode):
                raise OSError
        except OSError:
            raise VideoError("file_not_found", 404) from None

        trash = root / TRASH_FOLDER
        destination = trash / relative

        if destination.exists():
            destination = destination.with_name(f"{destination.stem}.{int(time.time())}{destination.suffix}")

        try:
            destination.parent.mkdir(parents=True, exist_ok=True)
            # Jellyfin must not list the trash as a second copy of the film.
            (trash / ".ignore").touch(exist_ok=True)
            os.replace(target, destination)

            if target.parent != root:
                try:
                    target.parent.rmdir()
                except OSError:
                    pass
        except OSError:
            raise VideoError("trash_failed", 500) from None

        self.library.jellyfin.changed(self.library._remote_path(target), "Deleted")
        return {"trashed": destination.relative_to(root).as_posix()}

    def _drop_stale_parts(self, root):
        """Remove parts of an upload that stopped. Called with the lock held; touches only this module's parts."""
        cutoff = time.time() - STALE_PART_SECONDS

        for upload_id, item in list(self._uploads.items()):
            if item["touched"] < cutoff:
                item["part"].unlink(missing_ok=True)
                self._uploads.pop(upload_id)

        active = {item["part"] for item in self._uploads.values()}

        for part in root.glob(PART_PREFIX + "*.part"):
            try:
                if part not in active and part.stat().st_mtime < cutoff:
                    part.unlink()
            except OSError:
                continue


def register_video_sync_routes(app, library, security=None):
    sync = VideoSync(library)
    app.config["KOTIBOT_VIDEO_SYNC"] = sync

    def answer(work):
        # The security gate has already verified the signature; only the one sync device may continue.
        if getattr(g, "kotibot_device_id", "") != SYNC_DEVICE_ID:
            return jsonify({"ok": False, "error": "sync_device_required"}), 403

        sync.last_seen = int(time.time())

        try:
            result = work()
        except VideoError as exc:
            return jsonify({"ok": False, "error": exc.code}), exc.status
        except OSError:
            LOGGER.warning("Video sync storage error", exc_info=True)
            return jsonify({"ok": False, "error": "storage_unavailable"}), 500

        return result if not isinstance(result, dict) else jsonify({"ok": True, **result})

    def body():
        data = request.get_json(silent=True)
        return data if isinstance(data, dict) else {}

    @app.route("/api/videos/sync/folders", methods=["POST"])
    def api_videos_sync_folders():
        return answer(sync.folders)

    @app.route("/api/videos/sync/manifest", methods=["POST"])
    def api_videos_sync_manifest():
        data = body()
        return answer(lambda: sync.manifest(data.get("folder")))

    # A GET, so a stopped download can resume with a Range header (Werkzeug honours ranges only on GET). The
    # folder and file are in the path, which the signature covers; the Range header is not signed and only
    # chooses which bytes of the signed file come back.
    @app.route("/api/videos/sync/files/<folder_id>/<path:relative>", methods=["GET"])
    def api_videos_sync_download(folder_id, relative):
        return answer(lambda: send_file(
            sync.file_for_download(folder_id, relative), mimetype="application/octet-stream",
            as_attachment=True, conditional=True, max_age=0))

    @app.route("/api/videos/sync/uploads", methods=["POST"])
    def api_videos_sync_upload_start():
        data = body()
        return answer(lambda: sync.start_upload(data.get("folder"), data.get("path"), data.get("size"),
                                                data.get("mtime")))

    # The offset is in the path, not the query, because the signature covers the path and not the query.
    @app.route("/api/videos/sync/uploads/<upload_id>/<int:offset>", methods=["PUT"])
    def api_videos_sync_upload_chunk(upload_id, offset):
        if (request.content_length or 0) > CHUNK_BYTES:
            return jsonify({"ok": False, "error": "bad_chunk"}), 400

        data = request.get_data(cache=False)
        return answer(lambda: sync.add_chunk(upload_id, offset, data))

    @app.route("/api/videos/sync/uploads/<upload_id>", methods=["DELETE"])
    def api_videos_sync_upload_cancel(upload_id):
        return answer(lambda: sync.cancel_upload(upload_id) or {})

    @app.route("/api/videos/sync/trash", methods=["POST"])
    def api_videos_sync_trash():
        data = body()
        return answer(lambda: sync.trash(data.get("folder"), data.get("path")))

    # -- the key, for the Videos page (an Admin's signed-in browser, not the helper) ---------------------------
    # These live at /api/videos/sync-key, outside the device-signed /api/videos/sync/ prefix.

    def admin_answer(work):
        if security is None or security.dashboard_session_role() != "admin":
            return jsonify({"ok": False, "error": "admin_required"}), 403

        response = jsonify({"ok": True, **work()})
        response.headers["Cache-Control"] = "no-store"
        return response

    def audit(event):
        try:
            security.audit(event, status=200)
        except Exception:  # an audit failure must not undo or hide the change itself
            LOGGER.warning("Video sync key audit failed", exc_info=True)

    @app.route("/api/videos/sync-key", methods=["GET"])
    def api_videos_sync_key_status():
        return admin_answer(lambda: {**security.device_key_summary(SYNC_DEVICE_ID),
                                     "lastSeen": sync.last_seen or None})

    @app.route("/api/videos/sync-key", methods=["POST"])
    def api_videos_sync_key_issue():
        data = body()

        def issue():
            issued = security.issue_device_key(SYNC_DEVICE_ID, rotate=bool(data.get("rotate")))

            if issued.get("alreadyIssued"):
                return {"issued": True, "already": True, "keyID": issued.get("keyID")}

            audit("video_sync_key_issued")
            return {"issued": True, "already": False, "keyID": issued["keyID"], "secret": issued["secret"]}

        return admin_answer(issue)

    @app.route("/api/videos/sync-key", methods=["DELETE"])
    def api_videos_sync_key_revoke():
        def revoke():
            security.revoke_device_key(SYNC_DEVICE_ID)
            audit("video_sync_key_revoked")
            return {"issued": False}

        return admin_answer(revoke)
