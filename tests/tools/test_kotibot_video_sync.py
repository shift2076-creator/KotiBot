import importlib.util
import json
import logging
import os
import tempfile
import threading
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from flask import Flask
from werkzeug.serving import make_server

from subsystems.media import video_sync as server_rules
from subsystems.media.video_library import register_video_library_routes
from subsystems.security.kotibot_security import KotiBotSecurity, SecurityConfig
from subsystems.security.security_routes import register_security_routes
from tests.videos.test_video_library import LibraryCase

SPEC = importlib.util.spec_from_file_location(
    "kotibot_video_sync", Path(__file__).resolve().parents[2] / "tools" / "kotibot_video_sync.py")
helper = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(helper)

FILM = "Film (1950)/Film (1950).mkv"
NFO = "Film (1950)/Film (1950).nfo"


def entry(size, mtime=1000):
    return {"size": size, "mtime": mtime}


class RuleParityTests(unittest.TestCase):
    def test_the_helper_and_the_server_agree_on_which_paths_are_carried(self):
        for value in ("Film (1950)/Film (1950).mkv", "a/b.nfo", "Loose.mp4", "", "/x.mkv", "../x.mkv", "a//b.mkv",
                      ".h/x.mkv", "a/.x.mkv", "a\\b.mkv", "a/b/c/d.mkv", "Film/readme.txt", " a.mkv", None, 5,
                      "Ünï (1950)/Ünï (1950).MKV", "a/b.jpeg"):
            self.assertEqual(helper.clean_relative(value), server_rules.clean_relative(value), repr(value))
        self.assertEqual(helper.SIDECAR_SUFFIXES, server_rules.SIDECAR_SUFFIXES)
        self.assertEqual(helper.VIDEO_SUFFIXES, tuple(server_rules.VIDEO_SUFFIXES))
        self.assertEqual(helper.TRASH, server_rules.TRASH_FOLDER)
        from subsystems.media.video_library import film_folder
        for name in ("Film (1950).mkv", "Film (1950) - part a.mkv", "Film (1950)-trailer.mkv", "No year.mkv",
                     "Film (1850).mkv", "Film (2150).mkv", "(1950).mkv", "A (1950) B (1960).mkv"):
            self.assertEqual(helper.film_folder(name), film_folder(name), name)


class PlanTests(unittest.TestCase):
    def actions(self, server, local, base):
        return {path: action for action, path, _ in helper.plan(server, local, base)}

    def test_new_files_go_to_the_side_that_lacks_them(self):
        self.assertEqual(self.actions({FILM: entry(5)}, {NFO: entry(3)}, {}), {FILM: "download", NFO: "upload"})

    def test_identical_files_need_nothing(self):
        self.assertEqual(self.actions({FILM: entry(5, 1000)}, {FILM: entry(5, 1001)}, {}), {})

    def test_a_changed_sidecar_moves_alone_and_the_film_does_not(self):
        both = {FILM: entry(5000), NFO: entry(3, 1000)}
        self.assertEqual(self.actions(both, {FILM: entry(5000), NFO: entry(4, 2000)}, both), {NFO: "upload"})
        self.assertEqual(self.actions({FILM: entry(5000), NFO: entry(9, 3000)}, both, both), {NFO: "download"})

    def test_sidecar_changed_on_both_sides_takes_the_newer(self):
        base = {NFO: entry(3, 1000)}
        self.assertEqual(self.actions({NFO: entry(4, 3000)}, {NFO: entry(5, 2000)}, base), {NFO: "download"})
        self.assertEqual(self.actions({NFO: entry(4, 2000)}, {NFO: entry(5, 3000)}, base), {NFO: "upload"})
        self.assertEqual(self.actions({NFO: entry(4, 2000)}, {NFO: entry(5, 2000)}, base), {NFO: "conflict"})

    def test_a_film_that_differs_is_a_conflict_never_overwritten(self):
        self.assertEqual(self.actions({FILM: entry(5)}, {FILM: entry(6)}, {}), {FILM: "conflict"})
        self.assertEqual(self.actions({FILM: entry(5)}, {FILM: entry(6)}, {FILM: entry(5)}), {FILM: "conflict"})

    def test_removals_since_the_last_run_go_to_the_trash_on_the_other_side(self):
        base = {FILM: entry(5)}
        self.assertEqual(self.actions({FILM: entry(5)}, {}, base), {FILM: "trash_remote"})
        self.assertEqual(self.actions({}, {FILM: entry(5)}, base), {FILM: "trash_local"})

    def test_a_removed_file_that_changed_on_the_other_side_is_restored_not_trashed(self):
        base = {NFO: entry(3, 1000)}
        self.assertEqual(self.actions({NFO: entry(9, 5000)}, {}, base), {NFO: "download"})
        self.assertEqual(self.actions({}, {NFO: entry(9, 5000)}, base), {NFO: "upload"})

    def test_nothing_is_trashed_without_a_last_run(self):
        self.assertEqual(self.actions({FILM: entry(5)}, {}, {}), {FILM: "download"})

    def test_the_same_film_in_a_different_folder_is_a_layout_conflict_not_two_films(self):
        actions = self.actions({FILM: entry(5)}, {"Film (1950).mkv": entry(5)}, {})
        self.assertEqual(actions, {FILM: "conflict", "Film (1950).mkv": "conflict"})
        self.assertEqual(self.actions({FILM: entry(5)}, {"Other (1960).mkv": entry(5)}, {}),
                         {FILM: "download", "Other (1960).mkv": "upload"})

    def test_deletion_limit(self):
        self.assertEqual(helper.deletion_limit(0), 5)
        self.assertEqual(helper.deletion_limit(100), 20)


class EndToEndCase(LibraryCase):
    """The helper against a real KotiBot server on a loopback port, through the real signature check."""

    def setUp(self):
        super().setUp()
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        work = Path(temporary.name)
        self.mine = work / "unrelenting"
        self.mine.mkdir()
        self.state = work / "state"
        self.security = KotiBotSecurity(SecurityConfig(base_dir=work / "sec", allowed_origins=()))
        app = Flask(__name__)
        register_security_routes(app, {"security": self.security})
        register_video_library_routes(app, {"security": self.security, "owners_path": self.base / "o.json",
                                            "library": self.library})
        app.config["KOTIBOT_VIDEO_SYNC"].reserve = 0
        self.httpd = make_server("127.0.0.1", 0, app, threaded=True)
        thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(self.httpd.shutdown)
        key = self.security.issue_device_key("video-sync")
        self.folder_id = self.library.folders()[0]["id"]
        self.client = helper.Client(f"http://127.0.0.1:{self.httpd.server_port}", key["keyID"], key["secret"])
        self.lines = []
        logging.getLogger("werkzeug").setLevel(logging.ERROR)

    def run_sync(self, apply=True, allow_many=False):
        self.lines = []
        return helper.sync_folder(self.client, self.folder_id, "Videos", self.mine, self.state / "s.json", apply,
                                  allow_many, self.lines.append)

    def log(self):
        return "\n".join(self.lines)

    def mine_put(self, relative, data):
        path = self.mine / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path


class SyncRunTests(EndToEndCase):
    def test_dry_run_changes_nothing(self):
        self.put(FILM, b"film")
        result = self.run_sync(apply=False)
        self.assertTrue(result["dry"])
        self.assertIn("DOWNLOAD", self.log())
        self.assertEqual(list(self.mine.iterdir()), [])
        self.assertFalse(self.state.exists())

    def test_both_ways_then_in_step(self):
        film = self.put(FILM, b"film-bytes" * 1000)
        self.mine_put("Mine (1960)/Mine (1960).mkv", b"mine")
        result = self.run_sync()
        self.assertEqual(result["errors"], 0)
        self.assertEqual((self.mine / FILM).read_bytes(), b"film-bytes" * 1000)
        self.assertEqual(int((self.mine / FILM).stat().st_mtime), int(film.stat().st_mtime))
        self.assertEqual((self.videos / "Mine (1960)" / "Mine (1960).mkv").read_bytes(), b"mine")
        self.run_sync(apply=False)
        self.assertIn("already in step", self.log())

    def test_a_metadata_change_sends_only_the_metadata(self):
        self.put(FILM, b"film" * 1000)
        self.put(NFO, b"<movie>one</movie>")
        self.run_sync()
        film_before = (self.mine / FILM).stat().st_ino, (self.mine / FILM).stat().st_mtime_ns
        nfo = self.videos / NFO
        nfo.write_bytes(b"<movie>two, tagged on KotiBot</movie>")
        os.utime(nfo, (nfo.stat().st_atime, nfo.stat().st_mtime + 100))
        self.run_sync()
        self.assertIn("Film (1950).nfo", self.log())
        self.assertNotIn(".mkv", self.log().split("\n")[0])
        self.assertEqual((self.mine / NFO).read_bytes(), b"<movie>two, tagged on KotiBot</movie>")
        self.assertEqual(((self.mine / FILM).stat().st_ino, (self.mine / FILM).stat().st_mtime_ns), film_before)
        self.assertEqual(self.sync_actions(), [])

    def sync_actions(self):
        self.run_sync(apply=False)
        return [line for line in self.lines if line.startswith("  ")]

    def test_a_metadata_change_made_here_goes_up(self):
        self.put(FILM, b"film")
        self.put(NFO, b"old")
        self.run_sync()
        mine = self.mine / NFO
        mine.write_bytes(b"edited here")
        os.utime(mine, (mine.stat().st_atime, mine.stat().st_mtime + 100))
        self.run_sync()
        self.assertEqual((self.videos / NFO).read_bytes(), b"edited here")

    def test_a_film_removed_here_is_trashed_on_kotibot_not_deleted(self):
        self.put(FILM, b"film")
        self.put("Keep (1951)/Keep (1951).mkv", b"keep")
        for number in range(8):
            self.put(f"F{number} (19{60 + number})/F{number} (19{60 + number}).mkv", b"x")
        self.run_sync()
        (self.mine / FILM).unlink()
        self.run_sync()
        self.assertEqual((self.videos / ".kotibot-trash" / FILM).read_bytes(), b"film")
        self.assertFalse((self.videos / FILM).exists())
        self.assertFalse((self.mine / FILM).exists())
        self.assertEqual(self.sync_actions(), [])

    def test_a_film_removed_on_kotibot_is_trashed_here_not_deleted(self):
        self.put(FILM, b"film")
        for number in range(8):
            self.put(f"F{number} (19{60 + number})/F{number} (19{60 + number}).mkv", b"x")
        self.run_sync()
        (self.videos / FILM).unlink()
        self.run_sync()
        self.assertEqual((self.mine / ".kotibot-trash" / FILM).read_bytes(), b"film")
        self.assertFalse((self.mine / FILM).exists())

    def test_a_film_that_differs_is_reported_and_left_alone(self):
        self.put(FILM, b"on kotibot")
        self.mine_put(FILM, b"on my disk!")
        self.run_sync()
        self.assertIn("CONFLICT", self.log())
        self.assertEqual((self.videos / FILM).read_bytes(), b"on kotibot")
        self.assertEqual((self.mine / FILM).read_bytes(), b"on my disk!")

    def test_an_unmounted_drive_cannot_empty_kotibot(self):
        for number in range(10):
            self.put(f"F{number} (19{60 + number})/F{number} (19{60 + number}).mkv", b"x")
        self.run_sync()
        for path in list(self.mine.rglob("*.mkv")):
            path.unlink()
        with self.assertRaises(helper.SyncError):
            self.run_sync()
        self.assertEqual(len(list(self.videos.rglob("*.mkv"))), 10)
        self.assertFalse((self.videos / ".kotibot-trash").exists())

    def test_too_many_removals_stop_the_run(self):
        for number in range(20):
            self.put(f"F{number} (19{40 + number})/F{number} (19{40 + number}).mkv", b"x")
        self.run_sync()
        for path in list(self.mine.rglob("*.mkv"))[:10]:
            path.unlink()
        with self.assertRaises(helper.SyncError):
            self.run_sync()
        self.assertEqual(len(list(self.videos.rglob("*.mkv"))), 20)
        self.run_sync(allow_many=True)
        self.assertEqual(len(list((self.videos / ".kotibot-trash").rglob("*.mkv"))), 10)

    def test_a_stopped_download_resumes(self):
        data = os.urandom(300_000)
        film = self.put(FILM, data)
        part = self.mine / f"{helper.PART_PREFIX}{__import__('hashlib').sha1(FILM.encode()).hexdigest()[:16]}.part"
        part.write_bytes(data[:100_000])
        self.run_sync()
        self.assertEqual((self.mine / FILM).read_bytes(), data)
        self.assertFalse(part.exists())
        self.assertEqual(int((self.mine / FILM).stat().st_mtime), int(film.stat().st_mtime))

    def test_a_wrong_key_is_refused_and_changes_nothing(self):
        self.put(FILM, b"film")
        bad = helper.Client(self.client.base, self.client.key_id, "not-the-secret")
        with self.assertRaises(helper.ApiError) as caught:
            helper.sync_folder(bad, self.folder_id, "Videos", self.mine, self.state / "s.json", True, False,
                               self.lines.append)
        self.assertEqual(caught.exception.status, 401)
        self.assertEqual(list(self.mine.iterdir()), [])

    def test_the_server_address_must_be_https_unless_this_computer(self):
        for bad in ("http://kotibot.lan", "ftp://x", "kotibot.lan"):
            with self.assertRaises(helper.SyncError, msg=bad):
                helper.Client(bad, "k", "s")
        helper.Client("https://kotibot.lan", "k", "s")
        helper.Client("http://127.0.0.1:5000", "k", "s")


class OrganizeTests(EndToEndCase):
    def test_loose_films_move_into_their_folders_and_then_match_kotibot(self):
        self.put(FILM, b"film")
        self.mine_put("Film (1950).mkv", b"film")
        self.mine_put("Film (1950).nfo", b"nfo")
        self.mine_put("Creepshow (1982) - part a.mkv", b"a")
        self.mine_put("No Year.mkv", b"x")
        self.mine_put("Already (1960)/Already (1960).mkv", b"y")
        lines = []
        self.assertEqual(helper.organize(self.mine, False, lines.append), 3)
        self.assertTrue((self.mine / "Film (1950).mkv").exists())
        self.assertEqual(helper.organize(self.mine, True, lines.append), 3)
        self.assertEqual((self.mine / FILM).read_bytes(), b"film")
        self.assertTrue((self.mine / NFO).exists())
        self.assertTrue((self.mine / "Creepshow (1982)" / "Creepshow (1982) - part a.mkv").exists())
        self.assertTrue((self.mine / "No Year.mkv").exists())
        self.run_sync(apply=False)
        self.assertNotIn("CONFLICT", self.log())

    def test_nothing_is_overwritten(self):
        self.mine_put("Film (1950).mkv", b"loose")
        self.mine_put(FILM, b"foldered")
        self.assertEqual(helper.organize(self.mine, True, lambda line: None), 0)
        self.assertEqual((self.mine / "Film (1950).mkv").read_bytes(), b"loose")
        self.assertEqual((self.mine / FILM).read_bytes(), b"foldered")


class SetupTests(unittest.TestCase):
    def test_the_key_file_must_be_private(self):
        with tempfile.TemporaryDirectory() as folder:
            directory = Path(folder)
            helper.write_private(directory / "key.json", json.dumps({"keyID": "k", "secret": "s"}))
            helper.write_private(directory / "config.json", json.dumps(
                {"server": "https://kotibot.lan", "folders": {}}))
            self.assertEqual((directory / "key.json").stat().st_mode & 0o777, 0o600)

            class Args:
                config_dir = str(directory)
                state_dir = None

            helper.load_client(Args)
            (directory / "key.json").chmod(0o640)
            with self.assertRaises(helper.SyncError):
                helper.load_client(Args)


if __name__ == "__main__":
    unittest.main()
