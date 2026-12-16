import json
import tempfile
import threading
import time
import unittest
from pathlib import Path

from flask import Flask

from subsystems.media.video_library import (
    CHUNK_BYTES, Jellyfin, VideoError, VideoLibrary, clean_upload_name, register_video_library_routes,
    title_and_year)
from subsystems.security.security_routes import VIDEO_CHUNK_BODY_LIMIT, home_area, request_body_limit


class FakeJellyfin:
    def __init__(self, libraries=None):
        self.ready = libraries is not None
        self._libraries = libraries or []
        self.calls = []
        self.updates = []
        self.refreshed = []
        self.refresh_done = threading.Event()

    def libraries(self):
        return self._libraries

    def heights(self):
        return {"/media/videos/Film (1950)/Film (1950).mp4": 720}

    def call(self, method, path, query=None, body=None):
        self.calls.append((method, path, query))

    def changed(self, path, kind):
        self.updates.append((path, kind))

    def refresh_new(self, path):
        self.refreshed.append(path)
        self.refresh_done.set()


class LibraryCase(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)
        self.videos = self.base / "videos"
        self.extra = self.base / "folders"
        self.recordings = self.base / "recordings"
        for folder in (self.videos, self.extra, self.recordings):
            folder.mkdir()
        self.jellyfin = FakeJellyfin()
        self.library = self.make()

    def make(self, **options):
        return VideoLibrary(
            [(self.videos, "/media/videos"), (self.extra, "/media/folders")], self.base / "owners.json",
            self.jellyfin, recording_dir=self.recordings, skip_list=self.base / "skip.txt",
            zones=lambda: ["Front Door"], reserve=0, **options)

    def put(self, relative, data=b"x", root=None):
        path = (root or self.videos) / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def upload(self, name, data, email="ann@example.com"):
        folder = self.library.folders()[0]["id"]
        upload = self.library.start_upload(folder, name, len(data), email)
        return self.library.add_chunk(upload["id"], 0, data, email)

    def by_file(self, email="ann@example.com", admin=False):
        return {video["file"]: video for video in self.library.catalog(email, admin)["videos"]}


class CatalogTests(LibraryCase):
    def test_lists_videos_only(self):
        self.put("Film (1950)/Film (1950).mp4", b"abc")
        self.put("notes.txt")
        self.put(".hidden.mp4")
        self.put("empty.mp4", b"")
        (self.videos / "link.mp4").symlink_to(self.videos / "notes.txt")
        found = self.library.catalog("a@x", False)
        self.assertEqual([(v["title"], v["year"], v["size"]) for v in found["videos"]], [("Film", 1950, 3)])
        self.assertEqual(found["folders"][0]["count"], 1)
        self.assertFalse(found["folders"][0]["removable"])
        self.assertFalse(found["folder_editing"])

    def test_jellyfin_folders_and_heights_and_unmounted_locations(self):
        (self.extra / "Home").mkdir()
        self.jellyfin = FakeJellyfin([
            {"Name": "Movies", "Locations": ["/media/videos"]},
            {"Name": "Home", "Locations": ["/media/folders/Home", "/media/folders/../x", "/elsewhere"]}])
        self.library = self.make()
        self.put("Film (1950)/Film (1950).mp4")
        found = self.library.catalog("a@x", True)
        self.assertEqual([f["name"] for f in found["folders"]], ["Movies", "Home"])
        self.assertEqual(found["videos"][0]["height"], 720)
        self.assertTrue(found["folder_editing"])

    def test_names(self):
        self.assertEqual(title_and_year("The Kid (1921).mkv"), ("The Kid", 1921))
        self.assertEqual(title_and_year("clip.mp4"), ("clip", None))
        self.assertEqual(clean_upload_name("../../a.MP4"), "a.MP4")
        for bad in ("", ".a.mp4", "a.exe", "a.mp4.sh", "x" * 300 + ".mp4"):
            self.assertEqual(clean_upload_name(bad), "", bad)


class UploadAndDeleteTests(LibraryCase):
    def test_a_person_deletes_their_own_upload_only(self):
        self.put("old.mp4")
        self.assertTrue(self.upload("mine.mp4", b"hello")["done"])
        self.assertEqual((self.videos / "mine.mp4").read_bytes(), b"hello")
        self.assertEqual(self.jellyfin.updates, [("/media/videos/mine.mp4", "Created")])
        self.assertTrue(self.by_file()["mine.mp4"]["can_delete"])
        self.assertFalse(self.by_file()["old.mp4"]["can_delete"])
        self.assertFalse(self.by_file("bob@example.com")["mine.mp4"]["can_delete"])

        with self.assertRaises(VideoError) as caught:
            self.library.delete(self.by_file()["old.mp4"]["id"], "ann@example.com", False)
        self.assertEqual(caught.exception.status, 403)

        self.library.delete(self.by_file()["mine.mp4"]["id"], "ann@example.com", False)
        self.assertFalse((self.videos / "mine.mp4").exists())
        self.assertEqual(json.loads((self.base / "owners.json").read_text()), {})

    def test_deleting_a_nightly_film_lists_it_to_be_skipped(self):
        self.put("Film (1950)/Film (1950).mp4")
        self.put("other.mp4", b"yy")
        videos = self.by_file(admin=True)
        self.library.delete(videos["other.mp4"]["id"], "", True)
        self.assertFalse((self.base / "skip.txt").exists())
        self.library.delete(videos["Film (1950).mp4"]["id"], "", True)
        self.assertEqual((self.base / "skip.txt").read_text(), "Film (1950)\n")
        self.assertFalse((self.videos / "Film (1950)").exists())

    def test_nothing_is_deleted_when_the_skip_cannot_be_recorded(self):
        path = self.put("Film (1950)/Film (1950).mp4")
        self.library.skip_list = self.base / "missing" / "skip.txt"
        with self.assertRaises(VideoError):
            self.library.delete(self.by_file(admin=True)[path.name]["id"], "", True)
        self.assertTrue(path.exists())

    def test_unknown_id_deletes_nothing(self):
        with self.assertRaises(VideoError):
            self.library.delete("../../etc/passwd", "", True)

    def test_chunks_must_arrive_in_order_from_their_owner_and_never_overwrite(self):
        folder = self.library.folders()[0]["id"]
        upload = self.library.start_upload(folder, "a.mp4", 6, "ann@example.com")["id"]
        for offset, data, email in ((3, b"def", "ann@example.com"), (0, b"abc", "bob@example.com"),
                                    (0, b"abcdefg", "ann@example.com")):
            with self.assertRaises(VideoError):
                self.library.add_chunk(upload, offset, data, email)
        self.assertFalse(self.library.add_chunk(upload, 0, b"abc", "ann@example.com")["done"])
        self.assertNotIn("a.mp4", self.by_file())
        with self.assertRaises(VideoError):
            self.library.start_upload(folder, "a.mp4", 6, "bob@example.com")
        self.assertTrue(self.library.add_chunk(upload, 3, b"def", "ann@example.com")["done"])
        with self.assertRaises(VideoError):
            self.library.start_upload(folder, "a.mp4", 6, "ann@example.com")
        self.assertEqual(list(self.videos.glob(".*.part")), [])

    def test_cancel_removes_the_part_and_space_is_checked(self):
        folder = self.library.folders()[0]["id"]
        upload = self.library.start_upload(folder, "a.mp4", 6, "a@x")["id"]
        self.library.cancel_upload(upload, "a@x")
        self.assertEqual(list(self.videos.iterdir()), [])
        self.library.reserve = 2 ** 62
        with self.assertRaises(VideoError) as caught:
            self.library.start_upload(folder, "a.mp4", 6, "a@x")
        self.assertEqual(caught.exception.status, 507)


class FilmFolderTests(LibraryCase):
    def test_a_name_with_a_year_goes_into_its_own_folder_with_parts_beside_it(self):
        self.upload("Salem's Lot (1979) - part a.mkv", b"aa")
        self.upload("Salem's Lot (1979) - part b.mkv", b"bb")
        folder = self.videos / "Salem's Lot (1979)"
        self.assertEqual(sorted(path.name for path in folder.iterdir()),
                         ["Salem's Lot (1979) - part a.mkv", "Salem's Lot (1979) - part b.mkv"])
        self.assertEqual([path.name for path in self.videos.iterdir()], ["Salem's Lot (1979)"])
        self.assertEqual(self.jellyfin.updates[0][0], "/media/videos/Salem's Lot (1979)/Salem's Lot (1979) - part a.mkv")

    def test_a_name_without_a_year_stays_loose(self):
        self.upload("holiday.mp4", b"x")
        self.assertTrue((self.videos / "holiday.mp4").is_file())

    def test_the_uploader_can_delete_it_and_the_empty_folder_goes(self):
        self.upload("Film (1950).mp4", b"x")
        video = self.by_file()["Film (1950).mp4"]
        self.assertTrue(video["can_delete"])
        self.library.delete(video["id"], "ann@example.com", False)
        self.assertFalse((self.videos / "Film (1950)").exists())

    def test_the_same_film_twice_is_refused(self):
        self.upload("Film (1950).mp4", b"x")
        with self.assertRaises(VideoError) as caught:
            self.upload("Film (1950).mp4", b"y")
        self.assertEqual(caught.exception.status, 409)

    def test_film_folder_names(self):
        from subsystems.media.video_library import film_folder
        self.assertEqual(film_folder("It (1990).mkv"), "It (1990)")
        self.assertEqual(film_folder("It (1990) - extras.mkv"), "It (1990)")
        self.assertEqual(film_folder("Creepshow (1982)-behindthescenes.mkv"), "Creepshow (1982)")
        self.assertIsNone(film_folder("holiday.mp4"))
        self.assertIsNone(film_folder("(1990).mp4"))


class RefreshOnUploadTests(LibraryCase):
    def upload_with(self, refresh, name="Film (1950).mp4"):
        folder = self.library.folders()[0]["id"]
        upload = self.library.start_upload(folder, name, 3, "ann@example.com", refresh)
        return self.library.add_chunk(upload["id"], 0, b"abc", "ann@example.com")

    def test_an_upload_asks_for_a_refresh_only_when_switched_on(self):
        self.assertTrue(self.upload_with(True)["done"])
        self.assertTrue(self.jellyfin.refresh_done.wait(2))
        self.assertEqual(self.jellyfin.refreshed, ["/media/videos/Film (1950)/Film (1950).mp4"])
        self.assertEqual(self.jellyfin.updates, [("/media/videos/Film (1950)/Film (1950).mp4", "Created")])

    def test_off_or_anything_but_true_asks_for_no_refresh(self):
        for value in (False, None, "yes", 1):
            self.upload_with(value, name=f"Film ({1950 + len(str(value))}) {id(value)}.mp4")
        time.sleep(.1)
        self.assertEqual(self.jellyfin.refreshed, [])

    def test_the_route_passes_the_switch_through(self):
        client = RouteTests.client(self, "user")
        folder = client.get("/api/videos").get_json()["folders"][0]["id"]
        upload = client.post("/api/videos/uploads", json={"folder": folder, "name": "a.mp4", "size": 3,
                                                          "refresh": True}).get_json()
        client.put(f"/api/videos/uploads/{upload['id']}?offset=0", data=b"abc", content_type="application/octet-stream")
        self.assertTrue(self.jellyfin.refresh_done.wait(2))


class JellyfinRefreshTests(unittest.TestCase):
    PATH = "/media/videos/Salem's Lot (1979).mkv"

    def jellyfin(self, replies):
        client = Jellyfin("http://jellyfin:8096", read_key=lambda: "a" * 32)
        client.calls = []

        def call(method, path, query=None, body=None):
            client.calls.append((method, path, query))
            return replies.pop(0) if method == "GET" else None

        client.call = call
        return client

    def test_waits_for_the_scan_then_refreshes_missing_metadata_only(self):
        client = self.jellyfin([{"Items": []}, {"Items": [{"Id": "ab12", "Path": self.PATH},
                                                           {"Id": "zz", "Path": "/other.mkv"}]}])
        waited = []
        self.assertTrue(client.refresh_new(self.PATH, waits=(1, 2, 3), sleep=waited.append))
        self.assertEqual(waited, [1, 2])
        method, path, query = client.calls[-1]
        self.assertEqual((method, path), ("POST", "/Items/ab12/Refresh"))
        self.assertEqual(query["ReplaceAllMetadata"], "false")
        self.assertEqual(query["ReplaceAllImages"], "false")
        self.assertEqual(client.calls[0][2]["SearchTerm"], "Salem's Lot")

    def test_gives_up_after_the_last_wait(self):
        client = self.jellyfin([{"Items": []}] * 3)
        self.assertFalse(client.refresh_new(self.PATH, waits=(1, 2, 3), sleep=lambda _: None))
        self.assertEqual([call[0] for call in client.calls], ["GET"] * 3)

    def test_does_nothing_without_a_key(self):
        client = Jellyfin("http://jellyfin:8096", read_key=lambda: "")
        self.assertFalse(client.refresh_new(self.PATH, waits=(1,), sleep=lambda _: None))


class DuplicateTests(LibraryCase):
    def wait(self):
        for _ in range(200):
            result = self.library.duplicates()
            if not result["pending"]:
                return result
            time.sleep(.01)
        self.fail("hashing did not finish")

    def test_identical_files_and_same_titles(self):
        self.put("Nosferatu (1922)/Nosferatu (1922).mp4", b"same")
        self.put("nosferatu_copy.mp4", b"same")
        self.put("Metropolis (1927).mp4", b"one version")
        self.put("Metropolis.avi", b"another")
        self.put("Other (1930).mp4", b"samf")
        self.put("Remake (1930).mp4", b"r1")
        self.put("Remake (1990).mp4", b"r2 longer")
        result = self.wait()
        videos = {v["id"]: v["file"] for v in self.library.catalog("", True)["videos"]}
        groups = {g["kind"]: sorted(videos[i] for i in g["ids"]) for g in result["groups"]}
        self.assertEqual(len(result["groups"]), 2)
        self.assertEqual(groups["identical"], ["Nosferatu (1922).mp4", "nosferatu_copy.mp4"])
        self.assertEqual(groups["title"], ["Metropolis (1927).mp4", "Metropolis.avi"])
        self.assertEqual(result["wasted"], 4)


class FolderTests(LibraryCase):
    def test_add_and_remove(self):
        (self.extra / "Old").mkdir()
        self.jellyfin = FakeJellyfin([{"Name": "Old", "Locations": ["/media/folders/Old"]}])
        self.library = self.make()
        self.library.add_folder("Home videos", "homevideos")
        self.assertTrue((self.extra / "Home videos").is_dir())
        self.assertEqual(self.jellyfin.calls[-1][2]["paths"], "/media/folders/Home videos")
        for name, kind in (("../x", "movies"), ("a/b", "movies"), ("ok", "music"), ("old", "movies")):
            with self.assertRaises(VideoError):
                self.library.add_folder(name, kind)
        main, old = self.library.folders()
        with self.assertRaises(VideoError):
            self.library.remove_folder(main["id"])
        self.library.remove_folder(old["id"])
        self.assertEqual(self.jellyfin.calls[-1][:2], ("DELETE", "/Library/VirtualFolders"))
        self.assertTrue((self.extra / "Old").is_dir())

    def test_no_api_key_means_no_jellyfin_calls(self):
        jellyfin = Jellyfin("http://172.18.0.1:8096", read_key=lambda: "")
        self.assertFalse(jellyfin.ready)
        with self.assertRaises(VideoError):
            jellyfin.libraries()


class RecordingTests(LibraryCase):
    def test_list_and_delete(self):
        self.put("2026-12-08/2026-12-08 12-14-00 Front Door Porch phone.mp4", root=self.recordings)
        self.put("2026-12-08/.x.staging.mp4", root=self.recordings)
        found = self.library.recordings(True)["recordings"]
        self.assertEqual([(r["zone"], r["camera"]) for r in found], [("Front Door", "Porch phone")])
        self.assertTrue(found[0]["url"].startswith("/api/video-file/2026-12-08/2026-12-08%2012-14-00"))
        self.library.delete_recording(found[0]["id"])
        self.assertEqual(self.library.recordings(True)["recordings"], [])


class Security:
    def __init__(self, role):
        self.role = role

    def dashboard_session_email(self):
        return "ann@example.com"

    def dashboard_session_role(self):
        return self.role


class RouteTests(LibraryCase):
    def client(self, role):
        app = Flask(__name__)
        register_video_library_routes(app, {"security": Security(role), "library": self.library})
        return app.test_client()

    def test_admin_only_routes(self):
        client = self.client("user")
        for response in (client.post("/api/videos/folders", json={"name": "a", "type": "movies"}),
                         client.delete("/api/videos/folders/x"), client.delete("/api/videos/recordings/x")):
            self.assertEqual(response.status_code, 403)

    def test_upload_over_http(self):
        client = self.client("user")
        folder = client.get("/api/videos").get_json()["folders"][0]["id"]
        upload = client.post("/api/videos/uploads", json={"folder": folder, "name": "a.mp4", "size": 3}).get_json()
        done = client.put(f"/api/videos/uploads/{upload['id']}?offset=0", data=b"abc",
                          content_type="application/octet-stream").get_json()
        self.assertTrue(done["done"])

    def test_request_rules(self):
        self.assertEqual(home_area("GET", "/api/videos/recordings"), "monitor")
        self.assertEqual(home_area("DELETE", "/api/videos/recordings/ab"), "monitor")
        self.assertIsNone(home_area("GET", "/api/videos"))
        self.assertEqual(request_body_limit("/api/videos/uploads/ab"), VIDEO_CHUNK_BODY_LIMIT)
        self.assertEqual(VIDEO_CHUNK_BODY_LIMIT, CHUNK_BYTES)


if __name__ == "__main__":
    unittest.main()
