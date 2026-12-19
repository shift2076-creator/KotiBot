"""Sync a Videos folder with another computer through Syncthing (the Videos page, Admin only).

Syncthing runs beside KotiBot (deploy/stack/syncthing) and does the copying: both ways, only the files that
changed (so a changed .nfo or poster moves alone and the film is not sent again), and a file another computer
deletes or replaces on the Pi goes to Syncthing's trash can (.stversions) for 30 days. KotiBot only sets it up
and shows its progress, through Syncthing's REST API (https://docs.syncthing.net/rest/config.html), with the
API key in the credential ``syncthing-api-key``. Redirects are not followed.
"""
import json
import logging
import re
import time
from urllib import parse as urlparse
from urllib import request as urlrequest

from server_core.credentials import CredentialMissingError, read_text_credential

from .jellyfin_shelf import normalize_base_url
from .video_library import VideoError

LOGGER = logging.getLogger(__name__)

URL_ENVIRONMENT = "KOTIBOT_SYNCTHING_URL"
API_KEY_CREDENTIAL = "syncthing-api-key"
TIMEOUT_SECONDS = 10
MAX_JSON_BYTES = 4 * 1024 * 1024
STATUS_SECONDS = 5
TRASH_DAYS = "30"
FOLDER_PREFIX = "kotibot-"
# Where Syncthing's container sees what KotiBot sees under /library (deploy/stack/syncthing).
MOUNTS = (("/library/videos", "/folders/videos"), ("/library/folders", "/folders/video-folders"))
IGNORES = (".kotibot-upload-*", ".kotibot-trash")
DEVICE_ID = re.compile(r"^(?:[A-Z2-7]{7}-){7}[A-Z2-7]{7}$")
DEVICE_NAME = re.compile(r"^[^\x00-\x1f<>]{1,60}$")


def syncthing_path(local, mounts=MOUNTS):
    """The path of a KotiBot video folder as Syncthing sees it, or None when it is not under a shared mount."""
    text = str(local).rstrip("/")

    for here, there in mounts:
        if text == here or text.startswith(here + "/"):
            return there + text[len(here):]

    return None


class Syncthing:
    """The few Syncthing calls the page needs. Without an address and key it is simply not ready."""

    class _NoRedirect(urlrequest.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None

    def __init__(self, base_url, read_key=None, opener=None, clock=time.monotonic, mounts=MOUNTS):
        self.base_url = normalize_base_url(base_url)
        self._read_key = read_key or (lambda: read_text_credential(API_KEY_CREDENTIAL, required=True))
        self._opener = opener or urlrequest.build_opener(self._NoRedirect)
        self._clock = clock
        self._mounts = mounts
        self._seen = {}

    def _key(self):
        try:
            key = str(self._read_key() or "").strip()
        except (CredentialMissingError, RuntimeError, OSError):
            return ""

        return key if re.fullmatch(r"[0-9A-Za-z_-]{16,128}", key) else ""

    @property
    def ready(self):
        return bool(self.base_url and self._key())

    def call(self, method, path, query=None, body=None):
        key = self._key()

        if not self.base_url or not key:
            raise VideoError("syncthing_unavailable", 409)

        url = self.base_url + path + ("?" + urlparse.urlencode(query) if query else "")
        headers = {"X-API-Key": key, "Accept": "application/json"}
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
            raise VideoError("syncthing_unavailable", 502) from None

    # -- reading -----------------------------------------------------------------

    def status(self, folder_key):
        """This computer's ID, devices waiting to be accepted, devices already known, and one folder's progress."""
        mine = (self.call("GET", "/rest/system/status") or {}).get("myID")
        devices = [item for item in self.call("GET", "/rest/config/devices") or [] if item.get("deviceID") != mine]
        known = {item["deviceID"] for item in devices} | {mine}
        connections = (self.call("GET", "/rest/system/connections") or {}).get("connections") or {}
        pending = (self.call("GET", "/rest/cluster/pending/devices") or {})
        folder_id = FOLDER_PREFIX + folder_key
        linked = next((item for item in self.call("GET", "/rest/config/folders") or [] if item.get("id") == folder_id), None)
        return {
            "deviceID": mine,
            "devices": [
                {"id": item["deviceID"], "name": str(item.get("name") or "")[:60],
                 "connected": bool((connections.get(item["deviceID"]) or {}).get("connected"))}
                for item in devices],
            "pending": [
                {"id": device_id, "name": str((info or {}).get("name") or "")[:60]}
                for device_id, info in sorted(pending.items()) if device_id not in known],
            "folder": self._folder(folder_id, linked),
        }

    def _folder(self, folder_id, linked):
        if not linked:
            return {"linked": False}

        found = {"linked": True, "devices": [item.get("deviceID") for item in linked.get("devices") or []
                                              if item.get("deviceID")]}
        saved = self._seen.get(folder_id)

        if saved and self._clock() - saved[0] < STATUS_SECONDS:
            return {**found, **saved[1]}

        # Syncthing documents this call as expensive, so it is asked for at most once in a few seconds.
        info = self.call("GET", "/rest/db/status", {"folder": folder_id}) or {}
        progress = {key: info.get(key) for key in
                    ("state", "needFiles", "needBytes", "globalBytes", "inSyncBytes", "pullErrors")}
        self._seen[folder_id] = (self._clock(), progress)
        return {**found, **progress}

    # -- changing ----------------------------------------------------------------

    def accept(self, device_id, name):
        """Trust a computer so it can sync. Nothing is shared until a folder is linked to it."""
        if not DEVICE_ID.fullmatch(device_id or ""):
            raise VideoError("bad_device", 400)

        name = str(name or "").strip() or "Computer"

        if not DEVICE_NAME.fullmatch(name):
            raise VideoError("bad_device_name", 400)

        self.call("POST", "/rest/config/devices", body={
            "deviceID": device_id, "name": name, "addresses": ["dynamic"], "autoAcceptFolders": False})

    def link(self, folder_key, local_path, label, device_id):
        """Share one video folder with a computer that was accepted, both ways, with the trash can on."""
        folder_id = FOLDER_PREFIX + folder_key
        path = syncthing_path(local_path, self._mounts)

        if path is None:
            raise VideoError("folder_not_shared", 409)

        if not DEVICE_ID.fullmatch(device_id or ""):
            raise VideoError("bad_device", 400)

        if not any(item.get("deviceID") == device_id for item in self.call("GET", "/rest/config/devices") or []):
            raise VideoError("device_not_accepted", 409)

        self.call("POST", "/rest/config/folders", body={
            "id": folder_id, "label": str(label)[:60], "path": path, "type": "sendreceive",
            "devices": [{"deviceID": device_id}], "rescanIntervalS": 3600, "fsWatcherEnabled": True,
            "ignorePerms": True,
            "versioning": {"type": "trashcan", "params": {"cleanoutDays": TRASH_DAYS}}})
        self.call("PUT", "/rest/db/ignores", {"folder": folder_id}, {"ignore": list(IGNORES)})
        self._seen.pop(folder_id, None)

    def unlink(self, folder_key):
        """Stop syncing one folder. The files on both sides stay where they are."""
        folder_id = FOLDER_PREFIX + folder_key
        self.call("DELETE", "/rest/config/folders/" + urlparse.quote(folder_id, safe=""))
        self._seen.pop(folder_id, None)
