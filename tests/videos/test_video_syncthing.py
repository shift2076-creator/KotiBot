import json
import tempfile
import unittest
from pathlib import Path
from urllib import parse as urlparse

from flask import Flask

from subsystems.media.video_library import VideoError, register_video_library_routes
from subsystems.media.video_syncthing import Syncthing, syncthing_path
from tests.videos.test_video_library import FakeJellyfin, LibraryCase

ME = "AAAAAAA-BBBBBBB-CCCCCCC-DDDDDDD-EEEEEEE-FFFFFFF-GGGGGGG-HHHHHHH"
PC = "JJJJJJJ-KKKKKKK-LLLLLLL-MMMMMMM-NNNNNNN-PPPPPPP-QQQQQQQ-RRRRRRR"
KEY = "k" * 32


class Response:
    def __init__(self, payload):
        self._payload = json.dumps(payload).encode() if payload is not None else b""

    def read(self, limit=None):
        return self._payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class FakeSyncthingServer:
    """Just enough of Syncthing's REST API, answering through the opener the client is given."""

    def __init__(self):
        self.devices = [{"deviceID": ME, "name": "kotibot-syncthing"}]
        self.folders = []
        self.pending = {}
        self.connected = {}
        self.ignores = {}
        self.requests = []
        self.status_calls = 0
        self.down = False

    def open(self, request, timeout=None):
        if self.down:
            raise OSError("down")

        parts = urlparse.urlsplit(request.full_url)
        query = dict(urlparse.parse_qsl(parts.query))
        body = json.loads(request.data) if request.data else None
        self.requests.append((request.get_method(), parts.path, query, body, request.get_header("X-api-key")))
        method, path = request.get_method(), parts.path

        if path == "/rest/system/status":
            return Response({"myID": ME})

        if path == "/rest/system/connections":
            return Response({"connections": {key: {"connected": value} for key, value in self.connected.items()}})

        if path == "/rest/cluster/pending/devices":
            return Response(self.pending)

        if path == "/rest/config/devices" and method == "GET":
            return Response(self.devices)

        if path == "/rest/config/devices" and method == "POST":
            self.devices.append(body)
            self.pending.pop(body["deviceID"], None)
            return Response(None)

        if path == "/rest/config/folders" and method == "GET":
            return Response(self.folders)

        if path == "/rest/config/folders" and method == "POST":
            self.folders.append(body)
            return Response(None)

        if path.startswith("/rest/config/folders/") and method == "DELETE":
            folder_id = urlparse.unquote(path.rsplit("/", 1)[1])
            self.folders = [item for item in self.folders if item["id"] != folder_id]
            return Response(None)

        if path == "/rest/db/ignores" and method == "PUT":
            self.ignores[query["folder"]] = body["ignore"]
            return Response(None)

        if path == "/rest/db/status":
            self.status_calls += 1
            return Response({"state": "idle", "needFiles": 2, "needBytes": 10, "globalBytes": 100,
                             "inSyncBytes": 90, "pullErrors": 0, "extra": "dropped"})

        raise OSError("unexpected " + method + " " + path)


class Clock:
    now = 0.0

    def __call__(self):
        return self.now


class SyncthingClientTests(unittest.TestCase):
    def setUp(self):
        self.server = FakeSyncthingServer()
        self.clock = Clock()
        self.client = Syncthing("http://172.18.0.1:8384", lambda: KEY, self.server, self.clock)

    def test_not_ready_without_an_address_or_a_key(self):
        self.assertFalse(Syncthing("", lambda: KEY).ready)
        self.assertFalse(Syncthing("http://172.18.0.1:8384", lambda: "").ready)
        self.assertFalse(Syncthing("http://172.18.0.1:8384", lambda: "short").ready)
        self.assertTrue(self.client.ready)
        with self.assertRaises(VideoError) as raised:
            Syncthing("", lambda: KEY).call("GET", "/rest/system/status")
        self.assertEqual((raised.exception.code, raised.exception.status), ("syncthing_unavailable", 409))

    def test_every_call_carries_the_key_in_the_header_and_never_in_the_url(self):
        self.client.status("abc")
        self.assertTrue(self.server.requests)
        for method, path, query, body, key in self.server.requests:
            self.assertEqual(key, KEY)
            self.assertNotIn(KEY, path + json.dumps(query))

    def test_an_unreachable_syncthing_is_a_bad_gateway_not_a_crash(self):
        self.server.down = True
        with self.assertRaises(VideoError) as raised:
            self.client.status("abc")
        self.assertEqual((raised.exception.code, raised.exception.status), ("syncthing_unavailable", 502))

    def test_status_lists_waiting_and_known_computers_but_not_this_one(self):
        self.server.pending = {PC: {"name": "unrelenting"}, ME: {"name": "me"}}
        status = self.client.status("abc")
        self.assertEqual(status["deviceID"], ME)
        self.assertEqual(status["devices"], [])
        self.assertEqual(status["pending"], [{"id": PC, "name": "unrelenting"}])
        self.assertEqual(status["folder"], {"linked": False})

    def test_accept_then_link_shares_one_folder_both_ways_with_the_trash_can_and_ignores(self):
        self.client.accept(PC, "unrelenting")
        self.client.link("abc", "/library/videos", "Movies", PC)
        folder = self.server.folders[0]
        self.assertEqual((folder["id"], folder["path"], folder["type"]), ("kotibot-abc", "/folders/videos", "sendreceive"))
        self.assertEqual(folder["devices"], [{"deviceID": PC}])
        self.assertEqual(folder["versioning"], {"type": "trashcan", "params": {"cleanoutDays": "30"}})
        self.assertIn(".kotibot-upload-*", self.server.ignores["kotibot-abc"])
        self.assertEqual(self.server.devices[-1]["autoAcceptFolders"], False)

    def test_link_refuses_an_unknown_computer_a_bad_id_and_a_folder_that_is_not_shared(self):
        for args, code in (
            (("abc", "/library/videos", "Movies", PC), "device_not_accepted"),
            (("abc", "/library/videos", "Movies", "nope"), "bad_device"),
            (("abc", "/elsewhere/videos", "Movies", PC), "folder_not_shared"),
        ):
            with self.assertRaises(VideoError) as raised:
                self.client.link(*args)
            self.assertEqual(raised.exception.code, code)
        self.assertEqual(self.server.folders, [])

    def test_accept_validates_the_id_and_the_name(self):
        for device, name in (("", "x"), ("short", "x"), (PC.lower(), "x"), (PC, "<script>")):
            with self.assertRaises(VideoError):
                self.client.accept(device, name)
        self.assertEqual(len(self.server.devices), 1)

    def test_folders_added_on_the_page_map_under_the_second_shared_mount(self):
        self.assertEqual(syncthing_path("/library/folders/Documentaries"), "/folders/video-folders/Documentaries")
        self.assertEqual(syncthing_path("/library/videos/"), "/folders/videos")
        self.assertIsNone(syncthing_path("/library/videosX"))
        self.assertIsNone(syncthing_path("/etc"))

    def test_progress_is_trimmed_and_asked_for_at_most_once_in_a_few_seconds(self):
        self.client.accept(PC, "unrelenting")
        self.client.link("abc", "/library/videos", "Movies", PC)
        first = self.client.status("abc")["folder"]
        self.assertEqual(first["linked"], True)
        self.assertEqual((first["state"], first["needFiles"], first["inSyncBytes"]), ("idle", 2, 90))
        self.assertNotIn("extra", first)
        self.client.status("abc")
        self.assertEqual(self.server.status_calls, 1)
        self.clock.now = 6
        self.client.status("abc")
        self.assertEqual(self.server.status_calls, 2)

    def test_unlink_removes_only_the_folder_share_and_keeps_the_computer_accepted(self):
        self.client.accept(PC, "unrelenting")
        self.client.link("abc", "/library/videos", "Movies", PC)
        self.client.unlink("abc")
        self.assertEqual(self.server.folders, [])
        self.assertEqual(self.client.status("abc")["folder"], {"linked": False})
        self.assertEqual(len(self.server.devices), 2)


class SyncthingRouteTests(LibraryCase):
    def setUp(self):
        super().setUp()
        self.server = FakeSyncthingServer()
        self.client_api = Syncthing("http://172.18.0.1:8384", lambda: KEY, self.server,
                                    mounts=((str(self.videos), "/folders/videos"), (str(self.extra), "/folders/video-folders")))
        self.role = "admin"

        class Security:
            def dashboard_session_email(inner):
                return "admin@example.com"

            def dashboard_session_role(inner):
                return self.role

        self.app = Flask(__name__)
        register_video_library_routes(self.app, {
            "security": Security(), "owners_path": self.base / "owners.json", "library": self.library,
            "syncthing": self.client_api})
        self.http = self.app.test_client()
        self.folder_id = self.library.folders()[0]["id"]

    def test_only_an_admin_may_use_any_of_the_routes(self):
        self.role = "user"
        calls = (
            ("get", f"/api/videos/syncthing?folder={self.folder_id}", None),
            ("post", "/api/videos/syncthing/devices", {"id": PC, "name": "pc"}),
            ("post", f"/api/videos/syncthing/folders/{self.folder_id}", {"device": PC}),
            ("delete", f"/api/videos/syncthing/folders/{self.folder_id}", None),
        )
        for method, url, data in calls:
            response = getattr(self.http, method)(url, json=data) if data else getattr(self.http, method)(url)
            self.assertEqual((response.status_code, response.get_json()["error"]), (403, "admin_required"), url)
        self.assertEqual(self.server.requests, [])

    def test_the_whole_flow_through_the_routes(self):
        first = self.http.get(f"/api/videos/syncthing?folder={self.folder_id}").get_json()
        self.assertEqual(first["syncthing"]["ready"], True)
        self.assertEqual(first["syncthing"]["deviceID"], ME)
        self.assertEqual(self.http.post("/api/videos/syncthing/devices", json={"id": PC, "name": "unrelenting"}).status_code, 200)
        linked = self.http.post(f"/api/videos/syncthing/folders/{self.folder_id}", json={"device": PC})
        self.assertEqual(linked.status_code, 200)
        self.assertEqual(self.server.folders[0]["id"], "kotibot-" + self.folder_id)
        status = self.http.get(f"/api/videos/syncthing?folder={self.folder_id}").get_json()["syncthing"]["folder"]
        self.assertTrue(status["linked"])
        self.assertEqual(self.http.delete(f"/api/videos/syncthing/folders/{self.folder_id}").status_code, 200)
        self.assertEqual(self.server.folders, [])

    def test_a_folder_that_does_not_exist_is_a_404_and_a_missing_syncthing_says_not_ready(self):
        self.assertEqual(self.http.get("/api/videos/syncthing?folder=nope").status_code, 404)
        self.client_api._read_key = lambda: ""
        self.assertEqual(self.http.get(f"/api/videos/syncthing?folder={self.folder_id}").get_json()["syncthing"],
                         {"ready": False})

    def test_the_response_never_carries_the_api_key(self):
        text = self.http.get(f"/api/videos/syncthing?folder={self.folder_id}").get_data(as_text=True)
        self.assertNotIn(KEY, text)


if __name__ == "__main__":
    unittest.main()
