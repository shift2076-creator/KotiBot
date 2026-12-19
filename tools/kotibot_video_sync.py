#!/usr/bin/env python3
"""KotiBot Videos sync helper: mirrors a KotiBot video folder with a folder on this computer, in both directions.

Run it on the computer that holds the other copy (Python 3.9 or newer, standard library only):

    kotibot_video_sync.py init           # once: server address, the key shown on Settings, Videos, folder pairs
    kotibot_video_sync.py folders        # check the key and list the folders KotiBot offers
    kotibot_video_sync.py organize       # once, if films here sit loose: put each in its Title (Year) folder
    kotibot_video_sync.py run            # show the plan, change nothing
    kotibot_video_sync.py run --apply    # do it

Rules, all enforced here and again by the server:

* Files are compared one by one (size and whole-second modified time). A changed metadata file (.nfo, a poster,
  subtitles) moves by itself; the film beside it is not sent again.
* A film is never overwritten. If the same film name exists on both sides with different contents it is reported
  as a conflict and left alone.
* A file removed on one side since the last run is moved into ".kotibot-trash" on the other, never deleted.
* A run that would move more than a fifth of the files to the trash, or that finds one side empty after a run that
  saw files there (a drive that is not mounted), stops before changing anything unless --allow-many-deletes.
* The key is read from a file that only its owner can read, and is never printed.
"""

from __future__ import annotations

import argparse
import base64
import getpass
import hashlib
import hmac
import json
import os
import re
import secrets
import ssl
import stat
import sys
import time
from pathlib import Path
from urllib import error as urlerror
from urllib import parse as urlparse
from urllib import request as urlrequest

DEVICE_ID = "video-sync"
VIDEO_SUFFIXES = (".mp4", ".mkv", ".avi", ".mov", ".webm", ".m4v")
SIDECAR_SUFFIXES = (".nfo", ".jpg", ".jpeg", ".png", ".webp", ".srt", ".ass", ".ssa", ".sub", ".vtt")
TRASH = ".kotibot-trash"
PART_PREFIX = ".kotibot-sync-"
MAX_DEPTH = 3
MAX_NAME_BYTES = 200
CHUNK = 8 * 1024 * 1024
READ_BLOCK = 1024 * 1024
MTIME_SLOP = 2
MIN_DELETE_ALLOWANCE = 5
MAX_DELETE_FRACTION = 0.2
ATTEMPTS = 3
TIMEOUT = 60
LOOPBACK = ("localhost", "127.0.0.1", "[::1]")


class SyncError(Exception):
    pass


class ApiError(SyncError):
    def __init__(self, status, code):
        super().__init__(f"{status} {code}")
        self.status = status
        self.code = code


# -- the rules the server also applies ---------------------------------------------------------------------------

def sync_kind(name):
    suffix = Path(name).suffix.lower()

    if suffix in VIDEO_SUFFIXES:
        return "film"

    return "sidecar" if suffix in SIDECAR_SUFFIXES else ""


def clean_relative(value):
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


_FILM_FOLDER = re.compile(r"^(?P<folder>.+ \((?:18|19|20)\d\d\))")


def film_folder(name):
    """The ``Title (Year)`` folder Jellyfin wants a file in, from its name; None when the name has no year."""
    match = _FILM_FOLDER.match(Path(name).stem)
    return match["folder"] if match else None


def same(a, b):
    return a["size"] == b["size"] and abs(a["mtime"] - b["mtime"]) <= MTIME_SLOP


# -- planning (pure) ---------------------------------------------------------------------------------------------

def plan(server, local, base):
    """What to do, from KotiBot's files, this computer's files and the files both had after the last run.

    Each item is ``(action, path, reason)``; action is download, upload, trash_remote, trash_local or conflict."""
    actions = []
    # The same film name in a different folder on the two sides is a layout difference, not two films: sending it
    # would leave two copies. Report it (the "organize" command fixes this computer's side).
    names = {side: {} for side in ("server", "local")}

    for side, files in (("server", server), ("local", local)):
        for path in files:
            if sync_kind(path) == "film":
                names[side].setdefault(path.rsplit("/", 1)[-1], []).append(path)

    for path in sorted(set(server) | set(local)):
        s, l, b = server.get(path), local.get(path), base.get(path)

        if sync_kind(path) == "film" and bool(s) != bool(l):
            other = names["local" if s else "server"].get(path.rsplit("/", 1)[-1], [])

            if other and path not in other:
                actions.append(("conflict", path, "the same file name is in a different folder on the other side "
                                f"({other[0]}); run organize"))
                continue

        if s and l:
            if same(s, l):
                continue

            if sync_kind(path) == "film":
                actions.append(("conflict", path, "the film differs on the two sides; films are never overwritten"))
                continue

            s_changed = not (b and same(s, b))
            l_changed = not (b and same(l, b))

            if l_changed and not s_changed:
                actions.append(("upload", path, "changed here"))
            elif s_changed and not l_changed:
                actions.append(("download", path, "changed on KotiBot"))
            elif s["mtime"] > l["mtime"] + MTIME_SLOP:
                actions.append(("download", path, "changed on both; KotiBot's is newer"))
            elif l["mtime"] > s["mtime"] + MTIME_SLOP:
                actions.append(("upload", path, "changed on both; this one is newer"))
            else:
                actions.append(("conflict", path, "changed on both with the same time"))
        elif s:
            if b and same(s, b):
                actions.append(("trash_remote", path, "removed here since the last run"))
            else:
                actions.append(("download", path, "new on KotiBot" if not b else "changed on KotiBot"))
        elif l:
            if b and same(l, b):
                actions.append(("trash_local", path, "removed on KotiBot since the last run"))
            else:
                actions.append(("upload", path, "new here" if not b else "changed here"))

    return actions


def deletion_limit(base_count):
    return max(MIN_DELETE_ALLOWANCE, int(base_count * MAX_DELETE_FRACTION))


# -- the KotiBot connection --------------------------------------------------------------------------------------

def _b64(value):
    return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")


class Client:
    def __init__(self, server, key_id, secret, cafile=None, opener=None):
        parsed = urlparse.urlsplit(server)
        host = parsed.netloc.rsplit("@", 1)[-1].rsplit(":", 1)[0] if parsed.netloc else ""

        if parsed.scheme != "https" and not (parsed.scheme == "http" and host in LOOPBACK):
            raise SyncError("The server address must start with https:// (http:// only for this computer).")

        self.base = server.rstrip("/")
        self.key_id = key_id
        self._secret = secret.encode("utf-8")
        context = ssl.create_default_context(cafile=cafile) if parsed.scheme == "https" else None
        self._opener = opener or urlrequest.build_opener(
            *([urlrequest.HTTPSHandler(context=context)] if context else []), _NoRedirect())

    def _headers(self, method, path, body):
        timestamp = str(int(time.time()))
        nonce = secrets.token_hex(12)
        sha = hashlib.sha256(body).hexdigest()
        canonical = "\n".join((method, path, timestamp, nonce, sha)).encode("utf-8")
        signature = _b64(hmac.new(self._secret, canonical, hashlib.sha256).digest())
        return {"X-Device-ID": DEVICE_ID, "X-Koti-Key-ID": self.key_id, "X-Koti-Timestamp": timestamp,
                "X-Koti-Nonce": nonce, "X-Koti-Body-SHA256": sha, "X-Koti-Signature": signature}

    def open(self, method, path, payload=None, raw=None, extra=None):
        """One signed request, retried on a network failure. Returns the open response."""
        body = raw if raw is not None else (json.dumps(payload).encode("utf-8") if payload is not None else b"")
        last = None

        for attempt in range(ATTEMPTS):
            headers = self._headers(method, path, body)
            headers.update(extra or {})

            if payload is not None:
                headers["Content-Type"] = "application/json"

            request = urlrequest.Request(self.base + urlparse.quote(path), data=body or None, headers=headers,
                                         method=method)

            try:
                return self._opener.open(request, timeout=TIMEOUT)
            except urlerror.HTTPError as exc:
                try:
                    code = str(json.loads(exc.read(65536) or b"{}").get("error") or "")
                except ValueError:
                    code = ""

                raise ApiError(exc.code, code or "http_error") from None
            except (urlerror.URLError, OSError) as exc:
                last = exc
                time.sleep(1 + attempt * 2)

        raise SyncError(f"Could not reach KotiBot: {getattr(last, 'reason', last)}")

    def call(self, method, path, payload=None, raw=None):
        with self.open(method, path, payload, raw) as response:
            data = json.loads(response.read() or b"{}")

        if not data.get("ok", True):
            raise ApiError(200, str(data.get("error") or "failed"))

        return data


class _NoRedirect(urlrequest.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


# -- this computer's files ---------------------------------------------------------------------------------------

def scan_local(root):
    files = {}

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

            if stat.S_ISREG(info.st_mode) and info.st_size:
                files[relative] = {"size": info.st_size, "mtime": int(info.st_mtime)}

    return files


def trash_local(root, relative):
    target = root / relative
    destination = root / TRASH / relative

    if destination.exists():
        destination = destination.with_name(f"{destination.stem}.{int(time.time())}{destination.suffix}")

    destination.parent.mkdir(parents=True, exist_ok=True)
    os.replace(target, destination)

    if target.parent != root:
        try:
            target.parent.rmdir()
        except OSError:
            pass


def organize(root, apply, out=print):
    """Move loose files named ``Title (Year)...`` into their ``Title (Year)/`` folder, as Jellyfin and KotiBot want.

    Only this computer's folder changes, only files directly in it, and nothing is overwritten."""
    root = Path(root)
    moved = 0

    for path in sorted(root.iterdir()):
        folder = film_folder(path.name)

        if not folder or not path.is_file() or path.is_symlink() or not clean_relative(path.name):
            continue

        destination = root / folder / path.name

        if destination.exists():
            out(f"  skipped {path.name}: already in {folder}/")
            continue

        out(f"  {path.name} -> {folder}/")

        if apply:
            destination.parent.mkdir(exist_ok=True)
            os.replace(path, destination)

        moved += 1

    return moved


def human(size):
    for unit in ("B", "KiB", "MiB", "GiB"):
        if size < 1024 or unit == "GiB":
            return f"{size:.1f} {unit}" if unit != "B" else f"{size} B"

        size /= 1024


# -- transfers ---------------------------------------------------------------------------------------------------

def download(client, folder_id, root, relative, expected, out):
    target = root / relative

    if target.exists() and sync_kind(relative) == "film":
        raise SyncError("the film appeared here during the run; not overwritten")

    part = root / f"{PART_PREFIX}{hashlib.sha1(relative.encode()).hexdigest()[:16]}.part"
    have = part.stat().st_size if part.exists() else 0

    if have >= expected["size"]:
        part.unlink()
        have = 0

    path = f"/api/videos/sync/files/{folder_id}/{relative}"
    response = client.open("GET", path, extra={"Range": f"bytes={have}-"} if have else None)

    with response:
        if have and response.status != 206:
            have = 0

        with open(part, "ab" if have else "wb") as stream:
            while True:
                block = response.read(READ_BLOCK)

                if not block:
                    break

                stream.write(block)

    if part.stat().st_size != expected["size"]:
        raise SyncError(f"incomplete ({part.stat().st_size} of {expected['size']} bytes); it will resume next run")

    os.chmod(part, 0o644)
    os.utime(part, (expected["mtime"], expected["mtime"]))
    target.parent.mkdir(parents=True, exist_ok=True)
    os.replace(part, target)


def upload(client, folder_id, root, relative, expected):
    source = root / relative
    info = source.lstat()

    if info.st_size != expected["size"] or int(info.st_mtime) != expected["mtime"]:
        raise SyncError("changed while the run was going; it will be picked up next run")

    started = client.call("POST", "/api/videos/sync/uploads", {
        "folder": folder_id, "path": relative, "size": info.st_size, "mtime": expected["mtime"]})
    upload_id = started["id"]
    offset = 0

    try:
        with open(source, "rb") as stream:
            while offset < info.st_size:
                block = stream.read(min(CHUNK, info.st_size - offset))

                if not block:
                    raise SyncError("the file got shorter while it was being sent")

                client.call("PUT", f"/api/videos/sync/uploads/{upload_id}/{offset}", raw=block)
                offset += len(block)
    except (SyncError, OSError):
        try:
            client.call("DELETE", f"/api/videos/sync/uploads/{upload_id}")
        except SyncError:
            pass

        raise


# -- one folder --------------------------------------------------------------------------------------------------

def load_base(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return {k: v for k, v in data.get("files", {}).items() if isinstance(v, dict)}
    except (OSError, ValueError):
        return {}


def save_base(path, files):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    temporary = path.with_name(path.name + ".tmp")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)

    with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
        json.dump({"files": files}, stream)

    os.replace(temporary, path)


def sync_folder(client, folder_id, name, root, state_path, apply, allow_many, out=print):
    root = Path(root)

    if not root.is_dir():
        raise SyncError(f"{root} is not a folder here (is the drive mounted?)")

    base = load_base(state_path)
    server = {item["path"]: {"size": item["size"], "mtime": item["mtime"]}
              for item in client.call("POST", "/api/videos/sync/manifest", {"folder": folder_id})["files"]}
    local = scan_local(root)

    if base and (not server or not local) and not allow_many:
        raise SyncError("one side has no files but the last run saw some there; not continuing "
                        "(unmounted drive? use --allow-many-deletes if you really emptied it)")

    actions = plan(server, local, base)
    deletes = sum(1 for action, _, _ in actions if action.startswith("trash_"))

    if deletes > deletion_limit(len(base)) and not allow_many:
        raise SyncError(f"{deletes} files would go to the trash, more than a fifth of the {len(base)} last synced; "
                        "not continuing (use --allow-many-deletes if that is right)")

    labels = {"download": "DOWNLOAD", "upload": "UPLOAD", "trash_remote": "TRASH ON KOTIBOT",
              "trash_local": "TRASH HERE", "conflict": "CONFLICT"}
    sizes = {"download": server, "upload": local}
    total = {"download": 0, "upload": 0}

    for action, path, reason in actions:
        size = sizes.get(action, {}).get(path, {}).get("size", 0)
        total[action] = total.get(action, 0) + size
        out(f"  {labels[action]:<17} {path}" + (f" ({human(size)})" if size else "") + f"  - {reason}")

    out(f"{name}: {len(actions)} to do; download {human(total['download'])}, upload {human(total['upload'])}"
        if actions else f"{name}: already in step ({len(server)} files)")

    if not apply:
        return {"errors": 0, "conflicts": sum(a == "conflict" for a, _, _ in actions), "dry": True}

    errors = 0

    for action, path, _ in actions:
        try:
            if action == "download":
                download(client, folder_id, root, path, server[path], out)
            elif action == "upload":
                upload(client, folder_id, root, path, local[path])
            elif action == "conflict":
                continue
        except ApiError as exc:
            errors += exc.code != "file_exists"
            out(f"  ! {path}: {exc.code}")
        except (SyncError, OSError) as exc:
            errors += 1
            out(f"  ! {path}: {exc}")

    # Removals last, so a failed transfer never costs a file.
    for action, path, _ in actions:
        try:
            if action == "trash_remote":
                client.call("POST", "/api/videos/sync/trash", {"folder": folder_id, "path": path})
            elif action == "trash_local":
                trash_local(root, path)
        except (SyncError, OSError) as exc:
            errors += 1
            out(f"  ! {path}: {exc}")

    # What both sides hold now is the starting point for the next run.
    after_server = {item["path"]: {"size": item["size"], "mtime": item["mtime"]}
                    for item in client.call("POST", "/api/videos/sync/manifest", {"folder": folder_id})["files"]}
    after_local = scan_local(root)
    save_base(state_path, {p: v for p, v in after_server.items() if p in after_local and same(v, after_local[p])})
    return {"errors": errors, "conflicts": sum(a == "conflict" for a, _, _ in actions), "dry": False}


# -- setup and command line --------------------------------------------------------------------------------------

def config_dir(args):
    return Path(args.config_dir or os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / (
        "" if args.config_dir else "kotibot-video-sync")


def state_dir(args):
    return Path(args.state_dir or os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state") / (
        "" if args.state_dir else "kotibot-video-sync")


def write_private(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    temporary = path.with_name(path.name + ".tmp")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)

    with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
        stream.write(text)

    os.replace(temporary, path)


def load_client(args):
    directory = config_dir(args)

    try:
        config = json.loads((directory / "config.json").read_text(encoding="utf-8"))
        key_path = directory / "key.json"

        if key_path.stat().st_mode & 0o077:
            raise SyncError(f"{key_path} can be read by others; run: chmod 600 {key_path}")

        key = json.loads(key_path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise SyncError("Not set up yet. Run: kotibot_video_sync.py init") from None
    except ValueError:
        raise SyncError("The saved settings are damaged. Run init again.") from None

    return config, Client(config["server"], str(key["keyID"]), str(key["secret"]), config.get("cafile") or None)


def command_init(args):
    directory = config_dir(args)
    server = input("KotiBot address (for example https://kotibot.lan): ").strip()
    key_id = input("Key ID (shown once on Settings, Videos, Sync to folder): ").strip()
    secret = getpass.getpass("Key secret (hidden): ").strip()
    cafile = input("Certificate file for KotiBot, or blank to use this computer's trusted ones: ").strip()
    folders = {}

    print("Folders to keep in step. Blank name to finish.")

    while True:
        name = input("  KotiBot folder name (e.g. Videos): ").strip()

        if not name:
            break

        folders[name] = input(f"  Folder on this computer for {name}: ").strip()

    write_private(directory / "key.json", json.dumps({"keyID": key_id, "secret": secret}))
    write_private(directory / "config.json", json.dumps(
        {"server": server, "cafile": cafile, "folders": folders}, indent=2))
    print(f"Saved in {directory}. Next: kotibot_video_sync.py folders")
    return 0


def command_folders(args):
    config, client = load_client(args)

    for item in client.call("POST", "/api/videos/sync/folders")["folders"]:
        mapped = config.get("folders", {}).get(item["name"])
        print(f"{item['name']}  ->  {mapped or '(not set up here)'}")

    return 0


def command_run(args):
    config, client = load_client(args)
    offered = {item["name"]: item["id"] for item in client.call("POST", "/api/videos/sync/folders")["folders"]}
    failed = 0

    for name, local in config.get("folders", {}).items():
        if name not in offered:
            print(f"{name}: KotiBot has no folder with this name; skipped")
            failed += 1
            continue

        print(f"{name} <-> {local}" + ("" if args.apply else "   (dry run: nothing is changed)"))

        try:
            result = sync_folder(client, offered[name], name, local, state_dir(args) / f"{offered[name]}.json",
                                 args.apply, args.allow_many_deletes)
            failed += result["errors"]
        except SyncError as exc:
            print(f"{name}: stopped: {exc}")
            failed += 1

    return 1 if failed else 0


def command_organize(args):
    config, _ = load_client(args)

    for name, local in config.get("folders", {}).items():
        print(f"{name}: {local}" + ("" if args.apply else "   (dry run: nothing is moved)"))
        count = organize(local, args.apply)
        print(f"{count} file(s) " + ("moved" if args.apply else "would move"))

    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="Keep a KotiBot video folder and a folder here in step.")
    parser.add_argument("--config-dir", help="settings folder (default ~/.config/kotibot-video-sync)")
    parser.add_argument("--state-dir", help="state folder (default ~/.local/state/kotibot-video-sync)")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init", help="save the address, key and folder pairs")
    commands.add_parser("folders", help="check the key and list KotiBot's folders")
    tidy = commands.add_parser("organize", help="put loose Title (Year) files here into Title (Year) folders")
    tidy.add_argument("--apply", action="store_true", help="make the changes")
    run = commands.add_parser("run", help="sync (a dry run unless --apply)")
    run.add_argument("--apply", action="store_true", help="make the changes")
    run.add_argument("--allow-many-deletes", action="store_true", help="skip the mass-removal safety stops")
    args = parser.parse_args(argv)

    try:
        return {"init": command_init, "folders": command_folders, "run": command_run,
                 "organize": command_organize}[args.command](args)
    except SyncError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("Stopped. Partly sent or received files resume next run.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
