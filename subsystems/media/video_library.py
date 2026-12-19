"""Videos page: the video catalog, uploads, duplicates, Jellyfin folders and security recordings.

KotiBot reads and writes the video folders it has mounted. Each is a pair "folder as KotiBot sees it=folder as
Jellyfin sees it" in ``KOTIBOT_VIDEO_ROOTS``; the first pair is the main video folder, and every pair after it is a
parent that new folders are made under. A browser never sends a path: videos, folders and recordings are named by an
id the server derives, and an id that is not in the current listing does nothing.

Folder changes need a Jellyfin API key (credential ``jellyfin-api-key``). Without it the page still lists, uploads
and deletes in the main folder.

Anyone signed in sees the catalog and uploads. A video is deleted by an Admin or by the person who uploaded it.
Recordings need Monitor access to see (``MONITOR_PREFIXES``) and an Admin to delete.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import secrets
import shutil
import time
from datetime import datetime
from pathlib import Path
from threading import Lock, Thread
from urllib import parse as urlparse
from urllib import request as urlrequest

from flask import jsonify, request

from server_core.credentials import CredentialMissingError, read_text_credential
from subsystems.media.jellyfin_shelf import normalize_base_url

LOGGER = logging.getLogger(__name__)

ROOTS_ENVIRONMENT = "KOTIBOT_VIDEO_ROOTS"
JELLYFIN_ENVIRONMENT = "KOTIBOT_JELLYFIN_URL"
API_KEY_CREDENTIAL = "jellyfin-api-key"
NOTIFICATIONS_ENVIRONMENT = "KOTIBOT_PIVAULT_NOTIFICATIONS"

VIDEO_SUFFIXES = (".mp4", ".mkv", ".avi", ".mov", ".webm", ".m4v")
FOLDER_TYPES = ("movies", "homevideos")
CHUNK_BYTES = 8 * 1024 * 1024
FREE_SPACE_RESERVE = 2 * 1024 * 1024 * 1024
MAX_UPLOADS_PER_PERSON = 4
STALE_PART_SECONDS = 24 * 60 * 60
PART_PREFIX = ".kotibot-upload-"
TIMEOUT_SECONDS = 10
REFRESH_WAITS = (3, 5, 8, 12, 20, 30)
MAX_JSON_BYTES = 8 * 1024 * 1024

_TITLE_YEAR = re.compile(r"^(?P<title>.*?)\s*\((?P<year>(?:18|19|20)\d\d)\)")
_FILM_FOLDER = re.compile(r"^(?P<folder>.+ \((?:18|19|20)\d\d\))")
_RECORDING = re.compile(r"^(\d{4}-\d\d-\d\d) (\d\d)-(\d\d)-(\d\d)\s*(.*)$")
_FOLDER_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 _.()-]{0,59}$")


class VideoError(Exception):
    def __init__(self, code, status=400):
        super().__init__(code)
        self.code = code
        self.status = status


def make_id(path):
    return hashlib.sha256(str(path).encode("utf-8", "surrogateescape")).hexdigest()[:24]


def parse_roots(value):
    """``local=jellyfin,...`` to a list of absolute path pairs; anything else is dropped."""
    roots = []

    for part in str(value or "").split(","):
        local, sep, remote = part.strip().partition("=")

        if sep and local.startswith("/") and remote.startswith("/"):
            roots.append((Path(local), remote.rstrip("/")))

    return roots


def title_and_year(name):
    stem = Path(name).stem
    match = _TITLE_YEAR.match(stem)

    if match and match["title"].strip():
        return match["title"].strip(), int(match["year"])

    return stem.strip() or name, None


def title_key(title):
    return "".join(ch for ch in title.casefold() if ch.isalnum())


def film_folder(name):
    """The ``Title (Year)`` folder a video belongs in, from its file name; None when the name has no year."""
    match = _FILM_FOLDER.match(Path(name).stem)
    return match["folder"] if match else None


def clean_upload_name(value):
    """The file name an upload is saved under, or '' when it cannot be used."""
    name = str(value or "").replace("\\", "/").rsplit("/", 1)[-1]
    name = "".join(ch for ch in name if ch.isprintable() and ch not in '<>:"|?*').strip()
    suffix = Path(name).suffix.lower()

    if not name or name.startswith(".") or suffix not in VIDEO_SUFFIXES or len(name.encode("utf-8")) > 200:
        return ""

    return name


def walk_videos(root):
    """Yield ``(path, stat)`` for each video under root. Hidden entries and symlinks are skipped."""
    for folder, folders, files in os.walk(root, followlinks=False):
        folders[:] = [name for name in folders if not name.startswith(".")]

        for name in files:
            if name.startswith(".") or Path(name).suffix.lower() not in VIDEO_SUFFIXES:
                continue

            path = Path(folder) / name

            try:
                info = path.lstat()
            except OSError:
                continue

            if path.is_symlink() or not info.st_size:
                continue

            yield path, info


def _write_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)

    with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
        json.dump(data, stream)
        stream.flush()
        os.fsync(stream.fileno())

    os.replace(temporary, path)


class Jellyfin:
    """The few library calls the page needs, with an API key. Redirects are not followed."""

    class _NoRedirect(urlrequest.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None

    def __init__(self, base_url, read_key=None, opener=None):
        self.base_url = normalize_base_url(base_url)
        self._read_key = read_key or (lambda: read_text_credential(API_KEY_CREDENTIAL, required=True))
        self._opener = opener or urlrequest.build_opener(self._NoRedirect)

    def _key(self):
        try:
            key = str(self._read_key() or "").strip()
        except (CredentialMissingError, RuntimeError, OSError):
            return ""

        return key if re.fullmatch(r"[0-9A-Za-z]{16,128}", key) else ""

    @property
    def ready(self):
        return bool(self.base_url and self._key())

    def call(self, method, path, query=None, body=None):
        key = self._key()

        if not self.base_url or not key:
            raise VideoError("jellyfin_key_missing", 409)

        url = self.base_url + path + ("?" + urlparse.urlencode(query) if query else "")
        headers = {"Authorization": f'MediaBrowser Token="{key}"', "Accept": "application/json"}
        data = None

        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"

        try:
            with self._opener.open(
                urlrequest.Request(url, data=data, headers=headers, method=method), timeout=TIMEOUT_SECONDS
            ) as response:
                payload = response.read(MAX_JSON_BYTES + 1)

            if len(payload) > MAX_JSON_BYTES:
                raise ValueError("too large")

            return json.loads(payload) if payload.strip() else None
        except (OSError, ValueError):
            raise VideoError("jellyfin_unavailable", 502) from None

    def libraries(self):
        found = self.call("GET", "/Library/VirtualFolders")
        return [item for item in found or [] if isinstance(item, dict) and item.get("Name")]

    def heights(self):
        """Picture height by Jellyfin path."""
        found = self.call("GET", "/Items", {
            "Recursive": "true", "IncludeItemTypes": "Movie,Video", "Fields": "Path,Height",
            "EnableTotalRecordCount": "false", "EnableImages": "false",
        })
        items = (found or {}).get("Items") or []
        return {item["Path"]: item["Height"] for item in items if item.get("Path") and item.get("Height")}

    def changed(self, path, kind):
        """Ask for a scan of one path. Best effort: Jellyfin also watches its folders."""
        if not self.ready:
            return

        try:
            self.call("POST", "/Library/Media/Updated", body={"Updates": [{"Path": path, "UpdateType": kind}]})
        except VideoError:
            LOGGER.warning("Jellyfin did not accept a library update")

    def refresh_new(self, path, waits=REFRESH_WAITS, sleep=time.sleep):
        """Once Jellyfin has scanned a new file, ask it to fetch that item's missing metadata and pictures.

        The scan is asynchronous, so look for the item a few times with growing waits (bounded, no polling after).
        Nothing already on the item is replaced. Returns whether a refresh was requested."""
        if not self.ready:
            return False

        title = title_and_year(Path(path).name)[0]
        query = {"Recursive": "true", "IncludeItemTypes": "Movie,Video", "SearchTerm": title, "Fields": "Path",
                 "EnableImages": "false", "EnableTotalRecordCount": "false", "Limit": "50"}

        for wait in waits:
            sleep(wait)

            try:
                found = (self.call("GET", "/Items", query) or {}).get("Items") or []
                match = next((item for item in found if item.get("Path") == path and item.get("Id")), None)

                if match:
                    self.call("POST", f"/Items/{urlparse.quote(str(match['Id']), safe='')}/Refresh", {
                        "Recursive": "false", "MetadataRefreshMode": "FullRefresh",
                        "ImageRefreshMode": "FullRefresh", "ReplaceAllMetadata": "false",
                        "ReplaceAllImages": "false"})
                    return True
            except VideoError:
                LOGGER.warning("Jellyfin did not accept a metadata refresh")
                return False

        LOGGER.warning("Jellyfin did not list an uploaded video in time to refresh its metadata")
        return False


class VideoLibrary:
    def __init__(self, roots, owners_path, jellyfin, *, recording_dir=None, skip_list=None, zones=None,
                 reserve=FREE_SPACE_RESERVE):
        self.roots = list(roots)
        self.owners_path = Path(owners_path)
        self.jellyfin = jellyfin
        self.recording_dir = Path(recording_dir) if recording_dir else None
        self.skip_list = Path(skip_list) if skip_list else None
        self.zones = zones or (lambda: [])
        self.reserve = reserve
        self._lock = Lock()
        self._uploads = {}
        self._hashes = {}
        self._hashing = False

    # -- folders ------------------------------------------------------------

    def _local_path(self, remote):
        """The mounted folder behind a Jellyfin location, or None."""
        remote = str(remote or "").rstrip("/")

        for local, base in self.roots:
            if remote == base:
                return local

            if remote.startswith(base + "/"):
                parts = remote[len(base) + 1:].split("/")

                if all(part not in ("", ".", "..") for part in parts):
                    return local.joinpath(*parts)

        return None

    def _remote_path(self, path):
        for local, base in self.roots:
            if path == local:
                return base

            if local in path.parents:
                return base + "/" + path.relative_to(local).as_posix()

        return ""

    def folders(self):
        """Folders the catalog covers: what Jellyfin lists, else the main folder alone."""
        found = []

        if self.jellyfin.ready:
            try:
                for library in self.jellyfin.libraries():
                    for location in library.get("Locations") or []:
                        local = self._local_path(location)

                        if local is not None and local.is_dir():
                            found.append((str(library["Name"]), local, str(location)))
            except VideoError:
                found = []

        main = self.roots[0] if self.roots else None

        if main and main[0].is_dir() and not any(local == main[0] for _, local, _ in found):
            found.insert(0, ("Videos", main[0], main[1]))

        return [
            {"id": make_id(local), "name": name, "path": local, "remote": remote,
             "removable": not (main and local == main[0])}
            for name, local, remote in found
        ]

    def _folder(self, folder_id):
        for folder in self.folders():
            if folder["id"] == folder_id:
                return folder

        raise VideoError("folder_not_found", 404)

    def add_folder(self, name, kind):
        name = " ".join(str(name or "").split())

        if not _FOLDER_NAME.match(name) or name.endswith("."):
            raise VideoError("folder_name_invalid")

        if kind not in FOLDER_TYPES:
            raise VideoError("folder_type_invalid")

        if len(self.roots) < 2:
            raise VideoError("folders_not_set_up", 409)

        if any(str(item["Name"]).casefold() == name.casefold() for item in self.jellyfin.libraries()):
            raise VideoError("folder_exists", 409)

        local, base = self.roots[1]
        target = local / name

        try:
            target.mkdir(mode=0o755, exist_ok=True)
        except OSError:
            raise VideoError("folder_not_writable", 500) from None

        if target.is_symlink():
            raise VideoError("folder_name_invalid")

        self.jellyfin.call("POST", "/Library/VirtualFolders", {
            "name": name, "collectionType": kind, "paths": f"{base}/{name}", "refreshLibrary": "true",
        })

    def remove_folder(self, folder_id):
        """Take a folder out of Jellyfin. Its files stay where they are."""
        folder = self._folder(folder_id)

        if not folder["removable"]:
            raise VideoError("folder_required", 409)

        library = next((item for item in self.jellyfin.libraries() if item["Name"] == folder["name"]), None)

        if library is None:
            raise VideoError("folder_not_found", 404)

        if len(library.get("Locations") or []) > 1:
            self.jellyfin.call("DELETE", "/Library/VirtualFolders/Paths", {
                "name": folder["name"], "path": folder["remote"], "refreshLibrary": "true"})
        else:
            self.jellyfin.call("DELETE", "/Library/VirtualFolders", {
                "name": folder["name"], "refreshLibrary": "true"})

    # -- catalog ------------------------------------------------------------

    def _owners(self):
        try:
            data = json.loads(self.owners_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

        return data if isinstance(data, dict) else {}

    def _scan(self, folders):
        seen = set()

        for folder in folders:
            for path, info in walk_videos(folder["path"]):
                if path not in seen:
                    seen.add(path)
                    yield folder, path, info

    def catalog(self, email, admin):
        folders = self.folders()
        owners = self._owners()
        heights = {}

        if self.jellyfin.ready:
            try:
                heights = self.jellyfin.heights()
            except VideoError:
                heights = {}

        videos = []
        counts = dict.fromkeys((folder["id"] for folder in folders), 0)

        for folder, path, info in self._scan(folders):
            title, year = title_and_year(path.name)
            counts[folder["id"]] += 1
            videos.append({
                "id": make_id(path),
                "title": title,
                "year": year,
                "file": path.name,
                "folder": folder["name"],
                "size": info.st_size,
                "added": int(info.st_mtime),
                "height": heights.get(self._remote_path(path)),
                "can_delete": bool(admin or (email and owners.get(str(path)) == email)),
            })

        videos.sort(key=lambda video: (video["title"].casefold(), video["year"] or 0))
        free = None

        if folders:
            try:
                free = shutil.disk_usage(folders[0]["path"]).free
            except OSError:
                pass

        return {
            "videos": videos,
            "folders": [{
                "id": folder["id"], "name": folder["name"], "path": folder["remote"],
                "count": counts[folder["id"]], "removable": folder["removable"],
            } for folder in folders],
            "used": sum(video["size"] for video in videos),
            "free": free,
            "admin": bool(admin),
            "folder_editing": bool(admin and self.jellyfin.ready and len(self.roots) > 1),
        }

    def delete(self, video_id, email, admin):
        for folder, path, _ in self._scan(self.folders()):
            if make_id(path) != video_id:
                continue

            with self._lock:
                owners = self._owners()

                if not admin and not (email and owners.get(str(path)) == email):
                    raise VideoError("not_your_upload", 403)

                # Record the skip first: if it cannot be written, nothing is deleted.
                self._remember_deleted(path)

                try:
                    path.unlink()
                except OSError:
                    raise VideoError("delete_failed", 500) from None

                if owners.pop(str(path), None) is not None:
                    _write_json(self.owners_path, owners)

            if path.parent != folder["path"]:
                try:
                    path.parent.rmdir()  # only succeeds when empty
                except OSError:
                    pass

            self.jellyfin.changed(self._remote_path(path), "Deleted")
            return

        raise VideoError("video_not_found", 404)

    def _remember_deleted(self, path):
        """Tell the nightly video job not to download this film again.

        That job saves each film as ``<main>/<Title (Year)>/<Title (Year)>.mp4``, so only that shape is listed.
        """
        if not self.skip_list or not self.roots:
            return

        main = self.roots[0][0]

        if path.parent.parent != main or path.stem != path.parent.name or path.suffix != ".mp4":
            return

        try:
            with open(self.skip_list, "a", encoding="utf-8") as stream:
                stream.write(path.stem + "\n")
        except OSError:
            raise VideoError("skip_list_not_writable", 500) from None

    # -- uploads ------------------------------------------------------------

    def start_upload(self, folder_id, name, size, email, refresh=False):
        folder = self._folder(folder_id)
        name = clean_upload_name(name)

        if not name:
            raise VideoError("file_type_not_supported", 415)

        if not isinstance(size, int) or isinstance(size, bool) or size <= 0:
            raise VideoError("file_empty")

        # Jellyfin wants one folder per film: "Title (Year)/Title (Year).ext", parts and extras beside it.
        target = folder["path"] / (film_folder(name) or "") / name

        with self._lock:
            self._drop_stale_parts(folder["path"])

            if target.exists() or any(item["target"] == target for item in self._uploads.values()):
                raise VideoError("file_exists", 409)

            if sum(item["email"] == email for item in self._uploads.values()) >= MAX_UPLOADS_PER_PERSON:
                raise VideoError("too_many_uploads", 429)

            pending = sum(item["size"] - item["received"] for item in self._uploads.values())

            if shutil.disk_usage(folder["path"]).free - pending - size < self.reserve:
                raise VideoError("not_enough_space", 507)

            upload_id = secrets.token_hex(16)
            part = folder["path"] / f"{PART_PREFIX}{upload_id}.part"

            try:
                os.close(os.open(part, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644))
            except OSError:
                raise VideoError("folder_not_writable", 500) from None

            self._uploads[upload_id] = {
                "target": target, "part": part, "size": size, "received": 0, "email": email,
                "touched": time.time(), "busy": False, "refresh": refresh is True,
            }

        return {"id": upload_id, "chunk": CHUNK_BYTES}

    def _upload(self, upload_id, email):
        item = self._uploads.get(upload_id)

        if item is None or item["email"] != email:
            raise VideoError("upload_not_found", 404)

        return item

    def add_chunk(self, upload_id, offset, data, email):
        with self._lock:
            item = self._upload(upload_id, email)

            if item["busy"] or offset != item["received"]:
                raise VideoError("wrong_offset", 409)

            if not data or len(data) > CHUNK_BYTES or offset + len(data) > item["size"]:
                raise VideoError("bad_chunk")

            item["busy"] = True

        try:
            with open(item["part"], "r+b") as stream:
                stream.seek(offset)
                stream.write(data)
                stream.truncate()

                if offset + len(data) == item["size"]:
                    stream.flush()
                    os.fsync(stream.fileno())
        except OSError:
            self.cancel_upload(upload_id, email)
            raise VideoError("write_failed", 500) from None

        with self._lock:
            item["received"] = offset + len(data)
            item["touched"] = time.time()
            item["busy"] = False

            if item["received"] < item["size"]:
                return {"received": item["received"], "done": False}

            self._uploads.pop(upload_id, None)

            if item["target"].exists():
                item["part"].unlink(missing_ok=True)
                raise VideoError("file_exists", 409)

            try:
                item["target"].parent.mkdir(exist_ok=True)
                os.chmod(item["part"], 0o644)
                os.replace(item["part"], item["target"])
            except OSError:
                item["part"].unlink(missing_ok=True)
                raise VideoError("write_failed", 500) from None

            if email:
                owners = self._owners()
                owners[str(item["target"])] = email
                _write_json(self.owners_path, owners)

        remote = self._remote_path(item["target"])
        self.jellyfin.changed(remote, "Created")

        if item["refresh"]:
            Thread(target=self.jellyfin.refresh_new, args=(remote,), daemon=True).start()

        return {"received": item["size"], "done": True}

    def cancel_upload(self, upload_id, email):
        with self._lock:
            item = self._upload(upload_id, email)
            self._uploads.pop(upload_id, None)

        item["part"].unlink(missing_ok=True)

    def _drop_stale_parts(self, folder):
        """Remove parts left by an upload that stopped. Called with the lock held."""
        cutoff = time.time() - STALE_PART_SECONDS

        for upload_id, item in list(self._uploads.items()):
            if item["touched"] < cutoff and not item["busy"]:
                item["part"].unlink(missing_ok=True)
                self._uploads.pop(upload_id)

        active = {item["part"] for item in self._uploads.values()}

        for part in folder.glob(PART_PREFIX + "*.part"):
            try:
                if part not in active and part.lstat().st_mtime < cutoff:
                    part.unlink()
            except OSError:
                pass

    # -- duplicates ---------------------------------------------------------

    def duplicates(self):
        """Identical files (same size and SHA-256), then videos that only share a title.

        Only files of equal size are read, on one background thread, and results are kept in memory.
        """
        entries = [(path, info) for _, path, info in self._scan(self.folders())]
        sizes = {}

        for path, info in entries:
            sizes.setdefault(info.st_size, []).append((path, info))

        wanted = [(path, info.st_size, info.st_mtime_ns)
                  for group in sizes.values() if len(group) > 1 for path, info in group]

        with self._lock:
            missing = [key for key in wanted if key not in self._hashes]

            if missing and not self._hashing:
                self._hashing = True
                Thread(target=self._hash, args=(missing,), name="video-hash", daemon=True).start()

            digests = {key[0]: self._hashes.get(key) for key in wanted}

        same = {}

        for path, digest in digests.items():
            if digest:
                same.setdefault(digest, []).append(path)

        groups = []
        identical = set()
        wasted = 0
        info_by_path = dict(entries)

        for paths in same.values():
            if len(paths) < 2:
                continue

            paths.sort(key=lambda path: (title_and_year(path.name)[1] is None, info_by_path[path].st_mtime, str(path)))
            identical.update(paths)
            wasted += info_by_path[paths[0]].st_size * (len(paths) - 1)
            groups.append({"kind": "identical", "keep": make_id(paths[0]), "ids": [make_id(p) for p in paths]})

        titles = {}

        for path, _ in entries:
            title, year = title_and_year(path.name)
            titles.setdefault(title_key(title), []).append((path, year))

        for key, matches in titles.items():
            if not key or len(matches) < 2:
                continue

            years = {year for _, year in matches if year}

            # Different years are different films; a file with no year may be any of them.
            for year in sorted(years) or [None]:
                paths = [path for path, found in matches if found in (year, None)]

                if len(paths) > 1 and not set(paths) <= identical:
                    groups.append({"kind": "title", "keep": "", "ids": [make_id(p) for p in paths]})

        return {"groups": groups, "pending": len(missing), "wasted": wasted}

    def _hash(self, keys):
        try:
            for key in keys:
                digest = hashlib.sha256()

                try:
                    with open(key[0], "rb") as stream:
                        for block in iter(lambda: stream.read(1024 * 1024), b""):
                            digest.update(block)
                    value = digest.hexdigest()
                except OSError:
                    value = ""

                with self._lock:
                    self._hashes[key] = value
        finally:
            with self._lock:
                self._hashing = False

    # -- security recordings ------------------------------------------------

    def _recording_files(self):
        if not self.recording_dir or not self.recording_dir.is_dir():
            return []

        return [(path, info) for path, info in walk_videos(self.recording_dir) if ".staging" not in path.suffixes]

    def recordings(self, admin):
        zones = sorted({str(zone) for zone in self.zones() if zone}, key=len, reverse=True)
        found = []

        for path, info in self._recording_files():
            match = _RECORDING.match(path.stem)
            when = int(info.st_mtime)
            label = path.stem

            if match:
                day, hour, minute, second, label = match.groups()

                try:
                    when = int(datetime.fromisoformat(f"{day}T{hour}:{minute}:{second}").timestamp())
                except ValueError:
                    pass

            zone = next((z for z in zones if label == z or label.startswith(z + " ")), "")
            camera = label[len(zone):].strip() if zone else ""
            found.append({
                "id": make_id(path),
                "zone": zone or label or "Recording",
                "camera": camera,
                "when": when,
                "size": info.st_size,
                "url": "/api/video-file/" + urlparse.quote(path.relative_to(self.recording_dir).as_posix()),
            })

        found.sort(key=lambda item: item["when"], reverse=True)
        return {"recordings": found, "used": sum(item["size"] for item in found), "admin": bool(admin)}

    def delete_recording(self, recording_id):
        for path, _ in self._recording_files():
            if make_id(path) == recording_id:
                try:
                    path.unlink()
                except OSError:
                    raise VideoError("delete_failed", 500) from None

                return

        raise VideoError("recording_not_found", 404)


def register_video_library_routes(app, context):
    security = context.get("security")
    library = context.get("library")

    if library is None:
        notifications = os.environ.get(NOTIFICATIONS_ENVIRONMENT, "").strip()
        library = VideoLibrary(
            parse_roots(os.environ.get(ROOTS_ENVIRONMENT, "")),
            context["owners_path"],
            Jellyfin(os.environ.get(JELLYFIN_ENVIRONMENT, "")),
            recording_dir=context.get("recording_dir"),
            # The one folder under the notifications mount that KotiBot's user can write.
            skip_list=Path(notifications) / "decisions" / "deleted-videos.txt" if notifications else None,
            zones=context.get("zones"),
        )

    app.config["KOTIBOT_VIDEO_LIBRARY"] = library
    from subsystems.media.video_syncthing import URL_ENVIRONMENT as SYNCTHING_ENVIRONMENT, Syncthing

    syncthing = context.get("syncthing") or Syncthing(os.environ.get(SYNCTHING_ENVIRONMENT, ""))

    def person():
        if security is None:
            return "", False

        return str(security.dashboard_session_email() or "").strip().lower(), security.dashboard_session_role() == "admin"

    def answer(work, *, admin_only=False):
        email, admin = person()

        if admin_only and not admin:
            return jsonify({"ok": False, "error": "admin_required"}), 403

        try:
            result = work(email, admin)
        except VideoError as exc:
            return jsonify({"ok": False, "error": exc.code}), exc.status
        except OSError:
            LOGGER.warning("Video library storage error", exc_info=True)
            return jsonify({"ok": False, "error": "storage_unavailable"}), 500

        return jsonify({"ok": True, **(result or {})})

    def body():
        data = request.get_json(silent=True)
        return data if isinstance(data, dict) else {}

    @app.route("/api/videos", methods=["GET"])
    def api_videos():
        return answer(library.catalog)

    @app.route("/api/videos/duplicates", methods=["GET"])
    def api_videos_duplicates():
        return answer(lambda email, admin: library.duplicates())

    @app.route("/api/videos/<video_id>", methods=["DELETE"])
    def api_videos_delete(video_id):
        return answer(lambda email, admin: library.delete(video_id, email, admin))

    @app.route("/api/videos/uploads", methods=["POST"])
    def api_videos_upload_start():
        data = body()
        return answer(lambda email, admin: library.start_upload(
            str(data.get("folder") or ""), data.get("name"), data.get("size"), email, data.get("refresh")))

    @app.route("/api/videos/uploads/<upload_id>", methods=["PUT"])
    def api_videos_upload_chunk(upload_id):
        offset = request.args.get("offset", type=int)

        if offset is None or (request.content_length or 0) > CHUNK_BYTES:
            return jsonify({"ok": False, "error": "bad_chunk"}), 400

        data = request.get_data(cache=False)
        return answer(lambda email, admin: library.add_chunk(upload_id, offset, data, email))

    @app.route("/api/videos/uploads/<upload_id>", methods=["DELETE"])
    def api_videos_upload_cancel(upload_id):
        return answer(lambda email, admin: library.cancel_upload(upload_id, email))

    @app.route("/api/videos/folders", methods=["POST"])
    def api_videos_folder_add():
        data = body()
        return answer(lambda email, admin: library.add_folder(data.get("name"), data.get("type")), admin_only=True)

    @app.route("/api/videos/folders/<folder_id>", methods=["DELETE"])
    def api_videos_folder_remove(folder_id):
        return answer(lambda email, admin: library.remove_folder(folder_id), admin_only=True)

    @app.route("/api/videos/recordings", methods=["GET"])
    def api_videos_recordings():
        return answer(lambda email, admin: library.recordings(admin))

    @app.route("/api/videos/recordings/<recording_id>", methods=["DELETE"])
    def api_videos_recording_delete(recording_id):
        return answer(lambda email, admin: library.delete_recording(recording_id), admin_only=True)

    @app.route("/api/videos/syncthing", methods=["GET"])
    def api_videos_syncthing():
        def status(email, admin):
            if not syncthing.ready:
                return {"syncthing": {"ready": False}}

            return {"syncthing": {"ready": True, **syncthing.status(library._folder(request.args.get("folder", ""))["id"])}}

        return answer(status, admin_only=True)

    @app.route("/api/videos/syncthing/devices", methods=["POST"])
    def api_videos_syncthing_accept():
        data = body()
        return answer(lambda email, admin: syncthing.accept(str(data.get("id") or ""), data.get("name")), admin_only=True)

    @app.route("/api/videos/syncthing/folders/<folder_id>", methods=["POST"])
    def api_videos_syncthing_link(folder_id):
        data = body()

        def link(email, admin):
            folder = library._folder(folder_id)

            if not folder:
                raise VideoError("folder_not_found", 404)

            syncthing.link(folder["id"], folder["path"], folder["name"], str(data.get("device") or ""))

        return answer(link, admin_only=True)

    @app.route("/api/videos/syncthing/folders/<folder_id>", methods=["DELETE"])
    def api_videos_syncthing_unlink(folder_id):
        return answer(lambda email, admin: syncthing.unlink(folder_id), admin_only=True)
