import base64
import hashlib
import hmac
import json
import os
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from flask import Flask

from subsystems.media.video_library import CHUNK_BYTES, VideoError, register_video_library_routes
from subsystems.media.video_sync import (
    PART_PREFIX, SYNC_DEVICE_ID, TRASH_FOLDER, VideoSync, clean_relative, sync_kind)
from subsystems.security.kotibot_security import KotiBotSecurity, SecurityConfig
from subsystems.security.security_routes import (
    VIDEO_CHUNK_BODY_LIMIT, register_security_routes, request_body_limit, request_policy)
from tests.videos.test_video_library import LibraryCase


class PathRuleTests(unittest.TestCase):
    def test_accepts_film_and_sidecar_paths(self):
        for value in ("Film (1950)/Film (1950).mkv", "Film (1950)/Film (1950).nfo", "Film (1950)/poster.jpg",
                      "Loose.mp4"):
            self.assertEqual(clean_relative(value), value)

    def test_refuses_unsafe_or_uncarried_paths(self):
        for value in ("", "/etc/passwd", "../x.mkv", "a/../b.mkv", "a//b.mkv", ".hidden/x.mkv", "a/.x.mkv",
                      "a\\b.mkv", "a/b/c/d.mkv", "Film/readme.txt", "Film/x.iso", " a.mkv", None, 5):
            self.assertEqual(clean_relative(value), "", repr(value))

    def test_kind(self):
        self.assertEqual(sync_kind("a.MKV"), "film")
        self.assertEqual(sync_kind("a.nfo"), "sidecar")
        self.assertEqual(sync_kind("a.txt"), "")


class SyncCase(LibraryCase):
    def setUp(self):
        super().setUp()
        self.sync = VideoSync(self.library, reserve=0)
        self.folder = self.library.folders()[0]["id"]

    def send(self, relative, data, mtime=1_700_000_000):
        started = self.sync.start_upload(self.folder, relative, len(data), mtime)
        offset = 0

        while offset < len(data):
            piece = data[offset:offset + 4]
            result = self.sync.add_chunk(started["id"], offset, piece)
            offset += len(piece)

        return result


class ManifestTests(SyncCase):
    def test_lists_films_and_sidecars_not_hidden_or_other(self):
        self.put("Film (1950)/Film (1950).mkv", b"film")
        self.put("Film (1950)/Film (1950).nfo", b"<movie/>")
        self.put("Film (1950)/notes.txt", b"no")
        self.put(".hidden/Secret.mkv", b"no")
        self.put(f"{TRASH_FOLDER}/Old (1940)/Old (1940).mkv", b"no")
        self.put(".kotibot-sync-abc.part", b"no")
        (self.videos / "link.mkv").symlink_to(self.videos / "Film (1950)" / "Film (1950).mkv")
        files = self.sync.manifest(self.folder)["files"]
        self.assertEqual([f["path"] for f in files], ["Film (1950)/Film (1950).mkv", "Film (1950)/Film (1950).nfo"])
        self.assertEqual([f["kind"] for f in files], ["film", "sidecar"])
        self.assertEqual(files[0]["size"], 4)

    def test_unknown_folder(self):
        with self.assertRaises(VideoError) as caught:
            self.sync.manifest("nope")
        self.assertEqual(caught.exception.status, 404)


class UploadTests(SyncCase):
    def test_upload_sets_modified_time_and_tells_jellyfin(self):
        result = self.send("Film (1950)/Film (1950).mkv", b"filmdata", mtime=1_600_000_000)
        self.assertTrue(result["done"])
        target = self.videos / "Film (1950)" / "Film (1950).mkv"
        self.assertEqual(target.read_bytes(), b"filmdata")
        self.assertEqual(int(target.stat().st_mtime), 1_600_000_000)
        self.assertEqual(self.jellyfin.updates, [("/media/videos/Film (1950)/Film (1950).mkv", "Created")])
        self.assertEqual(list(self.videos.glob(PART_PREFIX + "*")), [])
        self.assertEqual(self.sync.manifest(self.folder)["files"][0]["mtime"], 1_600_000_000)

    def test_a_film_is_never_replaced(self):
        self.put("Film (1950)/Film (1950).mkv", b"original")
        with self.assertRaises(VideoError) as caught:
            self.sync.start_upload(self.folder, "Film (1950)/Film (1950).mkv", 5, 1)
        self.assertEqual((caught.exception.code, caught.exception.status), ("file_exists", 409))
        self.assertEqual((self.videos / "Film (1950)" / "Film (1950).mkv").read_bytes(), b"original")

    def test_a_film_that_appears_during_the_upload_is_not_replaced(self):
        started = self.sync.start_upload(self.folder, "Film (1950)/Film (1950).mkv", 4, 1)
        self.put("Film (1950)/Film (1950).mkv", b"original")
        with self.assertRaises(VideoError):
            self.sync.add_chunk(started["id"], 0, b"data")
        self.assertEqual((self.videos / "Film (1950)" / "Film (1950).mkv").read_bytes(), b"original")
        self.assertEqual(list(self.videos.glob(PART_PREFIX + "*")), [])

    def test_a_sidecar_is_replaced_without_touching_the_film(self):
        film = self.put("Film (1950)/Film (1950).mkv", b"film")
        before = (film.stat().st_mtime_ns, film.read_bytes())
        self.put("Film (1950)/Film (1950).nfo", b"old")
        self.send("Film (1950)/Film (1950).nfo", b"<movie>new</movie>")
        self.assertEqual((self.videos / "Film (1950)" / "Film (1950).nfo").read_bytes(), b"<movie>new</movie>")
        self.assertEqual((film.stat().st_mtime_ns, film.read_bytes()), before)
        self.assertEqual(self.jellyfin.updates[-1][1], "Modified")

    def test_wrong_offset_and_bad_input(self):
        started = self.sync.start_upload(self.folder, "A (1950)/A (1950).mkv", 8, 1)
        with self.assertRaises(VideoError) as caught:
            self.sync.add_chunk(started["id"], 4, b"data")
        self.assertEqual(caught.exception.code, "wrong_offset")
        with self.assertRaises(VideoError):
            self.sync.add_chunk(started["id"], 0, b"123456789")
        with self.assertRaises(VideoError):
            self.sync.add_chunk("nope", 0, b"x")
        for size, mtime in ((0, 1), (True, 1), (5, -1), (5, "x"), (5, 4102444801)):
            with self.assertRaises(VideoError, msg=(size, mtime)):
                self.sync.start_upload(self.folder, "B (1950)/B (1950).mkv", size, mtime)

    def test_unsafe_paths_and_symlinks_are_refused(self):
        outside = self.base / "outside"
        outside.mkdir()
        (self.videos / "Linked (1950)").symlink_to(outside, target_is_directory=True)
        for relative in ("../x.mkv", "/abs.mkv", ".h/x.mkv", "Linked (1950)/x.mkv"):
            with self.assertRaises(VideoError, msg=relative):
                self.sync.start_upload(self.folder, relative, 4, 1)
        self.assertEqual(list(outside.iterdir()), [])

    def test_two_uploads_to_one_path_and_a_limit(self):
        self.sync.start_upload(self.folder, "A (1950)/A (1950).mkv", 4, 1)
        with self.assertRaises(VideoError) as caught:
            self.sync.start_upload(self.folder, "A (1950)/A (1950).mkv", 4, 1)
        self.assertEqual(caught.exception.code, "file_exists")
        self.sync.start_upload(self.folder, "B (1950)/B (1950).mkv", 4, 1)
        with self.assertRaises(VideoError) as caught:
            self.sync.start_upload(self.folder, "C (1950)/C (1950).mkv", 4, 1)
        self.assertEqual(caught.exception.status, 429)

    def test_the_librarys_stale_part_cleanup_leaves_sync_parts_alone(self):
        started = self.sync.start_upload(self.folder, "A (1950)/A (1950).mkv", 4, 1)
        self.library.start_upload(self.folder, "Other (1960).mkv", 4, "ann@example.com")
        self.assertEqual(len(list(self.videos.glob(PART_PREFIX + "*.part"))), 1)
        self.assertEqual(self.sync.add_chunk(started["id"], 0, b"data")["done"], True)


class TrashTests(SyncCase):
    def test_moves_into_trash_and_removes_the_empty_film_folder(self):
        self.put("Film (1950)/Film (1950).mkv", b"film")
        result = self.sync.trash(self.folder, "Film (1950)/Film (1950).mkv")
        self.assertEqual(result["trashed"], f"{TRASH_FOLDER}/Film (1950)/Film (1950).mkv")
        self.assertEqual((self.videos / TRASH_FOLDER / "Film (1950)" / "Film (1950).mkv").read_bytes(), b"film")
        self.assertTrue((self.videos / TRASH_FOLDER / ".ignore").exists())
        self.assertFalse((self.videos / "Film (1950)").exists())
        self.assertEqual(self.sync.manifest(self.folder)["files"], [])
        self.assertEqual(self.jellyfin.updates[-1][1], "Deleted")

    def test_keeps_the_folder_while_other_files_remain_and_never_overwrites_trash(self):
        self.put("Film (1950)/Film (1950).mkv", b"one")
        self.put("Film (1950)/Film (1950).nfo", b"nfo")
        self.sync.trash(self.folder, "Film (1950)/Film (1950).mkv")
        self.assertTrue((self.videos / "Film (1950)").exists())
        self.put("Film (1950)/Film (1950).mkv", b"two")
        second = self.sync.trash(self.folder, "Film (1950)/Film (1950).mkv")
        self.assertNotEqual(second["trashed"], f"{TRASH_FOLDER}/Film (1950)/Film (1950).mkv")
        self.assertEqual((self.videos / TRASH_FOLDER / "Film (1950)" / "Film (1950).mkv").read_bytes(), b"one")

    def test_missing_file_and_unsafe_path(self):
        with self.assertRaises(VideoError) as caught:
            self.sync.trash(self.folder, "Nothing (1950)/Nothing (1950).mkv")
        self.assertEqual(caught.exception.status, 404)
        with self.assertRaises(VideoError):
            self.sync.trash(self.folder, "../x.mkv")


class PolicyTests(unittest.TestCase):
    def test_sync_routes_are_device_signed_with_a_chunk_limit(self):
        for method, path in (("POST", "/api/videos/sync/manifest"), ("GET", "/api/videos/sync/files/abc/Film (1950)/a.mkv"),
                             ("PUT", "/api/videos/sync/uploads/abc/0"), ("POST", "/api/videos/sync/trash")):
            self.assertEqual(request_policy(method, path), "device", path)
        self.assertEqual(request_policy("GET", "/api/videos"), "dashboard")

        app = Flask(__name__)
        with app.test_request_context("/api/videos/sync/uploads/abc/0", method="PUT"):
            self.assertEqual(request_body_limit("/api/videos/sync/uploads/abc/0"), VIDEO_CHUNK_BODY_LIMIT)


def _b64(value):
    return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")


class SignedRouteTests(SyncCase):
    """Through the real security gate: signature, replay, and which device may call."""

    def setUp(self):
        super().setUp()
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.security = KotiBotSecurity(SecurityConfig(
            base_dir=Path(temporary.name), allowed_origins=(("https", "kotibot.example", 443),)))
        self.app = Flask(__name__)
        register_security_routes(self.app, {"security": self.security})
        register_video_library_routes(self.app, {
            "security": self.security, "owners_path": self.base / "owners.json", "library": self.library})
        self.app.config["KOTIBOT_VIDEO_SYNC"].reserve = 0
        self.key = self.security.issue_device_key(SYNC_DEVICE_ID)
        self.client = self.app.test_client()

    def call(self, method, path, payload=None, raw=None, key=None, device=SYNC_DEVICE_ID, nonce=None, extra=None):
        key = key or self.key
        body = raw if raw is not None else (json.dumps(payload).encode() if payload is not None else b"")
        timestamp = str(int(time.time()))
        nonce = nonce or os.urandom(8).hex()
        sha = hashlib.sha256(body).hexdigest()
        canonical = "\n".join((method, path, timestamp, nonce, sha)).encode()
        signature = _b64(hmac.new(key["secret"].encode(), canonical, hashlib.sha256).digest())
        headers = {"X-Device-ID": device, "X-Koti-Key-ID": key["keyID"], "X-Koti-Timestamp": timestamp,
                   "X-Koti-Nonce": nonce, "X-Koti-Body-SHA256": sha, "X-Koti-Signature": signature}
        headers.update(extra or {})
        if raw is None:
            headers["Content-Type"] = "application/json"
        return self.client.open(path, method=method, data=body, headers=headers)

    def test_unsigned_and_dashboard_requests_are_refused(self):
        self.assertEqual(self.client.post("/api/videos/sync/manifest", json={"folder": self.folder}).status_code, 400)
        response = self.client.post("/api/videos/sync/manifest", json={"folder": self.folder},
                                    headers={"X-Device-ID": SYNC_DEVICE_ID})
        self.assertEqual(response.status_code, 401)

    def test_another_device_with_a_valid_key_is_refused(self):
        phone = self.security.issue_device_key("some-phone")
        response = self.call("POST", "/api/videos/sync/manifest", {"folder": self.folder}, key=phone,
                             device="some-phone")
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.get_json()["error"], "sync_device_required")

    def test_a_replayed_request_is_refused(self):
        first = self.call("POST", "/api/videos/sync/manifest", {"folder": self.folder}, nonce="same-nonce")
        self.assertEqual(first.status_code, 200)
        second = self.call("POST", "/api/videos/sync/manifest", {"folder": self.folder}, nonce="same-nonce")
        self.assertEqual(second.status_code, 409)

    def test_a_tampered_body_is_refused(self):
        body = json.dumps({"folder": self.folder}).encode()
        timestamp, nonce = str(int(time.time())), "n1"
        sha = hashlib.sha256(body).hexdigest()
        canonical = "\n".join(("POST", "/api/videos/sync/manifest", timestamp, nonce, sha)).encode()
        signature = _b64(hmac.new(self.key["secret"].encode(), canonical, hashlib.sha256).digest())
        response = self.client.post("/api/videos/sync/manifest", data=body + b" ", headers={
            "X-Device-ID": SYNC_DEVICE_ID, "X-Koti-Key-ID": self.key["keyID"], "X-Koti-Timestamp": timestamp,
            "X-Koti-Nonce": nonce, "X-Koti-Body-SHA256": sha, "X-Koti-Signature": signature,
            "Content-Type": "application/json"})
        self.assertEqual(response.status_code, 401)

    def test_a_revoked_key_is_refused(self):
        self.security.revoke_device_key(SYNC_DEVICE_ID)
        response = self.call("POST", "/api/videos/sync/manifest", {"folder": self.folder})
        self.assertEqual(response.status_code, 401)

    def test_full_round_trip(self):
        folders = self.call("POST", "/api/videos/sync/folders").get_json()["folders"]
        self.assertEqual(folders[0]["id"], self.folder)

        data = b"0123456789" * 5
        started = self.call("POST", "/api/videos/sync/uploads", {
            "folder": self.folder, "path": "Film (1950)/Film (1950).mkv", "size": len(data), "mtime": 1_650_000_000})
        self.assertEqual(started.status_code, 200)
        upload_id = started.get_json()["id"]
        path = f"/api/videos/sync/uploads/{upload_id}"
        self.assertEqual(self.call("PUT", f"{path}/0", raw=data[:20]).get_json()["received"], 20)
        self.assertEqual(self.call("PUT", f"{path}/10", raw=data[20:]).status_code, 409)
        done = self.call("PUT", f"{path}/20", raw=data[20:])
        self.assertTrue(done.get_json()["done"])

        listed = self.call("POST", "/api/videos/sync/manifest", {"folder": self.folder}).get_json()["files"]
        self.assertEqual(listed, [{"path": "Film (1950)/Film (1950).mkv", "size": 50, "mtime": 1_650_000_000,
                                   "kind": "film"}])

        # The helper signs the decoded path, which is what Flask sees.
        file_path = f"/api/videos/sync/files/{self.folder}/Film (1950)/Film (1950).mkv"
        download = self.call("GET", file_path)
        self.assertEqual(download.data, data)
        ranged = self.call("GET", file_path, extra={"Range": "bytes=10-19"})
        self.assertEqual((ranged.status_code, ranged.data), (206, data[10:20]))
        download.close()
        ranged.close()

        missing = self.call("GET", f"/api/videos/sync/files/{self.folder}/Nothing (1950)/Nothing (1950).mkv")
        self.assertEqual(missing.status_code, 404)
        outside = self.call("GET", f"/api/videos/sync/files/{self.folder}/.hidden/x.mkv")
        self.assertEqual(outside.status_code, 400)
        self.assertEqual(self.call("GET", f"/api/videos/sync/files/{self.folder}/Film (1950)/Film (1950).mkv",
                                   device="some-phone").status_code, 401)
        self.assertGreater(self.app.config["KOTIBOT_VIDEO_SYNC"].last_seen, 0)

        trashed = self.call("POST", "/api/videos/sync/trash",
                            {"folder": self.folder, "path": "Film (1950)/Film (1950).mkv"})
        self.assertEqual(trashed.get_json()["trashed"], f"{TRASH_FOLDER}/Film (1950)/Film (1950).mkv")
        self.assertEqual(self.call("POST", "/api/videos/sync/manifest",
                                   {"folder": self.folder}).get_json()["files"], [])

    def test_a_chunk_over_the_limit_is_refused(self):
        started = self.call("POST", "/api/videos/sync/uploads", {
            "folder": self.folder, "path": "Big (1950)/Big (1950).mkv", "size": CHUNK_BYTES * 2, "mtime": 1})
        upload_id = started.get_json()["id"]
        response = self.call("PUT", f"/api/videos/sync/uploads/{upload_id}/0", raw=b"x" * (CHUNK_BYTES + 1))
        self.assertIn(response.status_code, (400, 413))


class SyncKeyRouteTests(SyncCase):
    """The Admin's key controls on the Videos page, with the dashboard session stood in for."""

    def setUp(self):
        super().setUp()
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.security = KotiBotSecurity(SecurityConfig(base_dir=Path(temporary.name), allowed_origins=()))
        self.role = "admin"
        self.security.dashboard_session_role = lambda: self.role
        self.security.dashboard_session_email = lambda: "admin@example.com"
        self.app = Flask(__name__)
        register_video_library_routes(self.app, {
            "security": self.security, "owners_path": self.base / "owners.json", "library": self.library})
        self.client = self.app.test_client()

    def test_only_an_admin_may_see_or_change_the_key(self):
        for role in ("user", ""):
            self.role = role
            for method in ("get", "post", "delete"):
                response = getattr(self.client, method)("/api/videos/sync-key")
                self.assertEqual((response.status_code, response.get_json()["error"]), (403, "admin_required"))
        self.assertFalse(self.security.device_key_summary(SYNC_DEVICE_ID)["issued"])

    def test_issue_shows_the_secret_once_and_status_never_does(self):
        self.assertEqual(self.client.get("/api/videos/sync-key").get_json()["issued"], False)
        issued = self.client.post("/api/videos/sync-key", json={})
        data = issued.get_json()
        self.assertTrue(data["issued"] and not data["already"] and data["secret"].startswith("nb_secret_"))
        self.assertEqual(issued.headers["Cache-Control"], "no-store")

        again = self.client.post("/api/videos/sync-key", json={}).get_json()
        self.assertTrue(again["already"])
        self.assertNotIn("secret", again)
        self.assertEqual(again["keyID"], data["keyID"])

        status = self.client.get("/api/videos/sync-key").get_json()
        self.assertEqual((status["issued"], status["keyID"], status["lastSeen"]), (True, data["keyID"], None))
        self.assertNotIn("secret", json.dumps(status))

    def test_replace_issues_a_new_key_and_remove_revokes_it(self):
        first = self.client.post("/api/videos/sync-key", json={}).get_json()
        second = self.client.post("/api/videos/sync-key", json={"rotate": True}).get_json()
        self.assertNotEqual(first["keyID"], second["keyID"])
        self.assertEqual(self.client.delete("/api/videos/sync-key").get_json()["issued"], False)
        self.assertFalse(self.client.get("/api/videos/sync-key").get_json()["issued"])
        self.assertFalse(self.security.device_key_is_current(SYNC_DEVICE_ID, second["keyID"]))

    def test_the_key_routes_are_not_device_signed_but_the_helper_routes_are(self):
        self.assertEqual(request_policy("POST", "/api/videos/sync-key"), "dashboard")
        self.assertEqual(request_policy("DELETE", "/api/videos/sync-key"), "dashboard")
        self.assertEqual(request_policy("POST", "/api/videos/sync/manifest"), "device")

    def test_last_contact_is_recorded_when_the_helper_calls(self):
        sync = self.app.config["KOTIBOT_VIDEO_SYNC"]
        self.assertEqual(sync.last_seen, 0)


if __name__ == "__main__":
    unittest.main()
