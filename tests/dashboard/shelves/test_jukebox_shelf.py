import importlib.util
import json
import unittest
from pathlib import Path
from urllib import parse as urlparse

from flask import Flask

from subsystems.media.calibre_shelf import Unavailable
from subsystems.media.jukebox_library import JukeboxLibrary
from subsystems.media.jukebox_shelf import (
    JukeboxShelf, Navidrome, recent_items, register_jukebox_shelf_routes)

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location(
    "set_jukebox_account", ROOT / "deploy/stack/kotibot/set_jukebox_account.py")
setter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(setter)

ACCOUNTS = {"ann@example.com": ("ann", "pw-a"), "bob@example.com": ("bob", "pw-b")}


def song(number, album, minutes_ago, title=None, artist="Tchaikovsky"):
    """A song as Navidrome's native API lists it; the play date counts back from 2026-12-06 12:00Z."""
    hour, minute = divmod(720 - minutes_ago, 60)
    return {"id": f"s{number}", "title": title or f"Song {number}", "album": f"Album {album}" if album else "",
            "albumId": f"al{album}" if album else "", "artist": artist, "albumArtist": artist,
            "playDate": f"2026-12-06T{hour:02d}:{minute:02d}:00Z"}


class RecentItemsTests(unittest.TestCase):
    def test_songs_in_a_row_from_one_album_show_the_album_once(self):
        items = recent_items([song(1, "A", 1), song(2, "A", 2), song(3, "A", 3), song(4, "B", 9)])
        self.assertEqual([(i["kind"], i["id"]) for i in items], [("album", "alA"), ("song", "s4")])
        self.assertEqual(items[0]["title"], "Album A")
        self.assertEqual(items[0]["cover"], "/api/shelves/jukebox/cover/alA")
        self.assertEqual(items[0]["path"], "/music/app/#/album/alA/show")

    def test_a_song_on_its_own_stays_a_song_with_artist_and_album(self):
        items = recent_items([song(1, "A", 1), song(2, "B", 2), song(3, "A", 3)])
        self.assertEqual([i["kind"] for i in items], ["song", "song", "song"])
        self.assertEqual(items[0]["subtitle"], "Tchaikovsky · Album A")
        self.assertEqual(items[0]["cover"], "/api/shelves/jukebox/cover/alA")

    def test_the_entries_are_capped_and_an_album_is_not_repeated(self):
        songs = [song(1, "A", 1), song(2, "A", 2), song(3, "B", 3), song(4, "A", 4), song(5, "A", 5), song(6, "C", 6),
                 song(7, "D", 7)]
        items = recent_items(songs)
        self.assertEqual([i["id"] for i in items], ["alA", "s3", "s6", "s7"])
        self.assertEqual(len(recent_items([song(n, f"Z{n}", n) for n in range(1, 60)])), 40)

    def test_songs_never_played_or_unusable_are_left_out(self):
        never = {**song(1, "A", 1), "playDate": "0001-01-01T00:00:00Z"}
        bad = {**song(2, "A", 2), "id": "../x"}
        self.assertEqual(recent_items([never, bad, None, "x", {"id": "s9", "title": "T"}]), [])
        self.assertEqual(recent_items("nope"), [])

    def test_a_deleted_song_is_left_out_though_navidrome_still_lists_its_plays(self):
        gone = {**song(1, "A", 1), "missing": True}
        self.assertEqual([i["id"] for i in recent_items([gone, {**song(2, "B", 2), "missing": False}])], ["s2"])

    def test_a_song_with_no_album_has_no_cover_and_never_groups(self):
        items = recent_items([song(1, None, 1), song(2, None, 2)])
        self.assertEqual([(i["kind"], i["cover"]) for i in items], [("song", ""), ("song", "")])


class FakeWeb:
    def __init__(self):
        self.calls = []
        self.fail = None
        self.history = {"ann": [song(1, "A", 1), song(2, "A", 2), song(3, "B", 5)], "bob": [song(4, "C", 3)]}
        self.sessions = {}
        self.new_albums = []

    def albums(self, session):
        return self.new_albums

    def sign_in(self, account):
        self.calls.append(("sign_in", account[0]))

        if self.fail == "sign_in":
            raise Unavailable("sign_in")

        count = len([c for c in self.calls if c[0] == "sign_in"])
        session = {"token": f"tok-{account[0]}-{count}", "user": account[0], "salt": "s", "sonic": "t"}
        self.sessions[account[0]] = session["token"]

        return session

    def songs(self, session):
        self.calls.append(("songs", session["user"]))

        if self.fail in ("network", "http_500"):
            raise Unavailable(self.fail)

        if self.sessions.get(session["user"]) != session["token"]:
            raise Unavailable("session")

        return self.history[session["user"]]

    def album_list(self, session, kind):
        self.calls.append(("album_list", session["user"], kind))

        return [{"id": f"{kind}1", "name": f"A {kind} album", "artist": "Q"}]

    def playlists(self, session):
        self.calls.append(("playlists", session["user"]))

        return [{"id": "pl9", "name": "Sunday", "songCount": 4}, {"name": "no id"}]

    def cover(self, session, album_id):
        self.calls.append(("cover", session["user"], album_id))

        if self.fail == "no_art":
            raise Unavailable("http_404")

        return "image/jpeg", b"JPG-" + session["user"].encode()


class ExtraListTests(unittest.TestCase):
    def setUp(self):
        self.web = FakeWeb()
        self.shelf = JukeboxShelf("http://nd", accounts=lambda: ACCOUNTS, web=self.web, clock=lambda: 1000.0)
        self.email = next(iter(ACCOUNTS))

    def test_only_the_lists_asked_for_are_read(self):
        self.assertNotIn("more", self.shelf.card(self.email))
        self.assertFalse([call for call in self.web.calls if call[0] in ("album_list", "playlists")])
        more = self.shelf.card(self.email, ("most", "playlists"))["more"]
        self.assertEqual(sorted(more), ["most", "playlists"])
        self.assertEqual(more["most"][0]["title"], "A frequent album")
        self.assertEqual(more["playlists"], [{
            "kind": "playlist", "id": "pl9", "title": "Sunday", "subtitle": "4 songs", "albumId": "pl-pl9",
            "path": "/music/app/#/playlist/pl9/show", "cover": "/api/shelves/jukebox/cover/pl-pl9"}])

    def test_the_random_pick_stays_put_for_ten_minutes(self):
        now = [1000.0]
        shelf = JukeboxShelf("http://nd", accounts=lambda: ACCOUNTS, web=self.web, clock=lambda: now[0])
        picks = lambda: len([call for call in self.web.calls if call[-1] == "random"])

        for later, expected in ((0, 1), (300, 1), (601, 2)):
            now[0] = 1000.0 + later
            shelf.card(self.email, ("random",))
            self.assertEqual(picks(), expected)

    def test_a_listed_cover_may_be_fetched(self):
        self.shelf.card(self.email, ("fav",))
        self.shelf.cover(self.email, "starred1")
        self.assertIn("starred1", [call[2] for call in self.web.calls if call[0] == "cover"])
        self.assertIsNone(self.shelf.cover(self.email, "unlisted"))


class Clock:
    now = 1000.0

    def __call__(self):
        return self.now


class ShelfTests(unittest.TestCase):
    def setUp(self):
        self.web = FakeWeb()
        self.clock = Clock()
        self.shelf = JukeboxShelf("http://nd", accounts=lambda: ACCOUNTS, web=self.web, clock=self.clock)

    def test_each_person_sees_only_their_own_history(self):
        ann = self.shelf.card("ann@example.com")
        bob = self.shelf.card("bob@example.com")
        self.assertEqual([i["id"] for i in ann["items"]], ["alA", "s3"])
        self.assertEqual([i["id"] for i in bob["items"]], ["s4"])
        self.assertEqual(self.shelf.card("eve@example.com"), {"ok": True, "available": False})

    def test_new_albums_are_listed_without_deleted_ones_and_their_covers_served(self):
        self.web.new_albums = [{"id": "alN", "name": "New One", "albumArtist": "Joplin"},
                               {"id": "alGone", "name": "Gone", "missing": True}, {"id": "../x", "name": "Bad"}]
        card = self.shelf.card("ann@example.com")
        self.assertEqual([(i["title"], i["subtitle"], i["path"]) for i in card["added"]],
                         [("New One", "Joplin", "/music/app/#/album/alN/show")])
        self.assertIn(b"JPG-ann", self.shelf.cover("ann@example.com", "alN"))

    def test_the_card_carries_a_fixed_per_person_watermark_seed(self):
        ann = self.shelf.card("ann@example.com")["seed"]
        self.assertRegex(ann, r"^[0-9a-f]{8}$")
        self.assertNotEqual(ann, self.shelf.card("bob@example.com")["seed"])
        self.clock.now += 31
        self.assertEqual(self.shelf.card("ann@example.com")["seed"], ann)

    def test_the_card_is_cached_and_the_session_reused(self):
        self.shelf.card("ann@example.com")
        self.shelf.card("ann@example.com")
        self.assertEqual([c[0] for c in self.web.calls], ["sign_in", "songs"])
        self.clock.now += 31
        self.shelf.card("ann@example.com")
        self.assertEqual([c[0] for c in self.web.calls], ["sign_in", "songs", "songs"])

    def test_an_ended_session_signs_in_again_once(self):
        self.shelf.card("ann@example.com")
        self.web.sessions["ann"] = "other"
        self.clock.now += 31
        self.assertTrue(self.shelf.card("ann@example.com")["available"])
        self.assertEqual([c[0] for c in self.web.calls].count("sign_in"), 2)

    def test_a_failure_is_unavailable_and_keeps_the_last_good_card(self):
        good = self.shelf.card("ann@example.com")
        self.web.fail = "network"
        self.clock.now += 31
        self.assertEqual(self.shelf.card("ann@example.com"), good)
        self.assertEqual(self.shelf.card("bob@example.com"),
                         {"ok": True, "available": False, "reason": "unavailable"})

    def test_a_wrong_password_is_not_retried_on_every_poll(self):
        self.web.fail = "sign_in"
        self.shelf.card("ann@example.com")
        self.shelf.card("ann@example.com")
        self.assertEqual(len(self.web.calls), 1)

    def test_covers_only_for_albums_on_the_persons_own_card(self):
        self.shelf.card("ann@example.com")
        self.assertEqual(self.shelf.cover("ann@example.com", "alA"), (b"JPG-ann", "image/jpeg"))
        self.assertIsNone(self.shelf.cover("ann@example.com", "alC"))
        self.assertIsNone(self.shelf.cover("ann@example.com", "../x"))
        self.assertIsNone(self.shelf.cover("eve@example.com", "alA"))

    def test_a_cover_is_fetched_once_and_a_missing_one_is_not_asked_again_for_a_while(self):
        self.shelf.card("ann@example.com")
        self.shelf.cover("ann@example.com", "alA")
        self.shelf.cover("ann@example.com", "alA")
        self.assertEqual([c[0] for c in self.web.calls].count("cover"), 1)
        self.web.fail = "no_art"
        self.assertIsNone(self.shelf.cover("ann@example.com", "alB"))
        self.assertIsNone(self.shelf.cover("ann@example.com", "alB"))
        self.assertEqual([c[0] for c in self.web.calls].count("cover"), 2)

    def test_bootstrap_answers_from_the_cache_only(self):
        self.assertEqual(self.shelf.bootstrap("eve@example.com"), {"ready": True, "available": False})
        self.shelf.card("ann@example.com")
        self.web.calls.clear()
        booted = self.shelf.bootstrap("ann@example.com")
        self.assertTrue(booted["ready"] and booted["available"])

    def test_routes_act_for_the_signed_in_person(self):
        class Security:
            def dashboard_session_email(self):
                return "ann@example.com"

        app = Flask(__name__)
        register_jukebox_shelf_routes(app, {"shelf": self.shelf, "security": Security()})
        client = app.test_client()
        self.assertEqual(client.get("/api/shelves/jukebox/card").get_json()["items"][0]["id"], "alA")
        self.assertEqual(client.get("/api/shelves/jukebox/cover/alA").data, b"JPG-ann")
        self.assertEqual(client.get("/api/shelves/jukebox/cover/alC").status_code, 404)
        self.assertEqual(client.post("/api/shelves/jukebox/card").status_code, 405)
        self.assertIn("kotibot_jukebox_bootstrap", app.extensions)


class FakeLibraryWeb(FakeWeb):
    """Navidrome's native lists, as the Music page reads them."""

    def __init__(self):
        super().__init__()
        self.tables = {
            "/api/album": [
                {"id": "alA", "name": "Swan Lake", "albumArtist": "Tchaikovsky", "albumArtistId": "art1", "maxYear": 1877,
                 "genres": [{"name": "Ballet"}], "starred": True, "playCount": 3, "songCount": 2, "duration": 7300.5,
                 "createdAt": "2026-01-01T00:00:00Z"},
                {"id": "alB", "name": "Al Green Live", "albumArtist": "Al Green", "genre": "Soul", "maxYear": 1972,
                 "createdAt": "2026-02-01T00:00:00Z", "participants": {"artist": [{"id": "art2", "name": "Al Green"}]}},
                {"id": "alC", "name": "Gone", "missing": True},
            ],
            "/api/song": [
                {"id": "s1", "albumId": "alA", "title": "Scene", "artist": "Kirov", "trackNumber": 2, "suffix": "flac",
                 "bitRate": 900},
                {"id": "s2", "albumId": "alA", "title": "Alabama Waltz", "trackNumber": 1, "suffix": "flac",
                 "bitRate": 1100},
            ],
            "/api/playlist": [{"id": "p1", "name": "Sunday"}],
            "/api/playlist/p1/tracks": [{"mediaFileId": "s1"}],
        }

    def _send(self, path, *, headers=None, data=None, max_bytes=0):
        route, _, query = path.partition("?")
        params = dict(urlparse.parse_qsl(query))
        self.calls.append(("get", route, params))

        if self.fail == "network":
            raise Unavailable("network")

        rows = self.tables[route]

        if "album_id" in params:
            rows = [row for row in rows if row["albumId"] == params["album_id"]]

        rows = rows[int(params["_start"]):int(params["_end"])]

        return 200, {}, json.dumps(rows).encode()


class MusicLibraryTests(unittest.TestCase):
    def setUp(self):
        self.web = FakeLibraryWeb()
        self.now = 1000.0
        self.shelf = JukeboxShelf("http://nd:4533", accounts=lambda: ACCOUNTS, web=self.web, clock=lambda: self.now)
        self.library = JukeboxLibrary(self.shelf)

    def titles(self, query):
        return [item["title"] for item in self.library.search("ann@example.com", query)["items"]]

    def test_every_album_comes_with_what_the_filters_need(self):
        reply = self.library.albums("ann@example.com")
        swan = reply["items"][0]
        self.assertEqual((swan["id"], swan["year"], swan["genres"], swan["runtime_minutes"]), ("alA", 1877, ["Ballet"], 121))
        self.assertEqual((swan["favorite"], swan["unwatched"], swan["playlists"]), (True, False, ["Sunday"]))
        self.assertEqual([item["id"] for item in reply["added"]], ["alB", "alA"])
        self.assertEqual(len(reply["items"]), 2)
        self.assertEqual(reply["people"]["Al Green"], "/api/shelves/jukebox/cover/ar-art2")

    def test_search_takes_whole_words_from_titles_songs_and_the_rest(self):
        self.assertEqual(self.titles("al"), ["Al Green Live"])
        self.assertEqual(self.titles("alabama"), ["Swan Lake"])
        self.assertEqual(self.titles("alab"), [])
        self.assertEqual(self.titles("kirov ballet 1877 sunday"), ["Swan Lake"])
        self.assertEqual(self.titles("  "), [])

    def test_the_library_is_read_once_and_again_after_a_while(self):
        self.titles("swan")
        self.titles("green")
        self.assertEqual([c[1] for c in self.web.calls if c[0] == "get"].count("/api/album"), 1)
        self.now += 301
        self.titles("swan")
        self.assertEqual([c[1] for c in self.web.calls if c[0] == "get"].count("/api/album"), 2)

    def test_one_album_lists_its_tracks_in_order_and_how_they_are_stored(self):
        item = self.library.album("ann@example.com", "alA")["item"]
        self.assertEqual(item["overview"], "1. Alabama Waltz \u00b7 2. Scene")
        self.assertEqual(item["quality"], ["FLAC", "1000 kbps"])
        self.assertEqual(item["path"], "/music/app/#/album/alA/show")
        self.assertFalse(self.library.album("ann@example.com", "nope")["available"])

    def test_only_this_persons_covers_are_allowed_and_failures_say_so(self):
        self.assertFalse(self.library.albums("eve@example.com")["available"])
        self.library.albums("ann@example.com")
        self.assertIsNotNone(self.shelf.cover("ann@example.com", "alB"))
        self.assertIsNone(self.shelf.cover("bob@example.com", "alB"))
        self.web.fail = "network"
        self.now += 301
        self.assertEqual(self.library.search("ann@example.com", "swan")["reason"], "unavailable")


class NavidromeTests(unittest.TestCase):
    class Opener:
        def __init__(self, status=200, body=b"{}", headers=None):
            self.seen = []
            self.status, self.body, self.headers = status, body, headers or {}

        def open(self, request, timeout=0):
            self.seen.append(request)
            outer = self

            class Response:
                headers = outer.headers

                def __enter__(self):
                    return self

                def __exit__(self, *args):
                    return False

                def read(self, count):
                    return outer.body[:count]

                def getcode(self):
                    return outer.status

            return Response()

    def test_sign_in_posts_json_under_the_base_path_and_returns_the_session(self):
        body = json.dumps({"token": "T", "username": "ann", "subsonicSalt": "S", "subsonicToken": "H"}).encode()
        opener = self.Opener(body=body)
        session = Navidrome("http://nd:4533", "/music", opener).sign_in(("ann", "pw"))
        self.assertEqual(session, {"token": "T", "user": "ann", "salt": "S", "sonic": "H"})
        request = opener.seen[0]
        self.assertEqual(request.full_url, "http://nd:4533/music/auth/login")
        self.assertEqual(json.loads(request.data), {"username": "ann", "password": "pw"})

    def test_a_refused_or_odd_sign_in_is_unavailable(self):
        for opener in (self.Opener(status=401), self.Opener(body=b"not json"), self.Opener(body=b"{}")):
            with self.assertRaises(Unavailable):
                Navidrome("http://nd", "/music", opener).sign_in(("ann", "pw"))

    def test_songs_ask_for_the_newest_plays_with_the_token_in_the_header(self):
        opener = self.Opener(body=b"[]")
        Navidrome("http://nd", "/music", opener).songs({"token": "T"})
        request = opener.seen[0]
        self.assertIn("/music/api/song?", request.full_url)
        self.assertIn("_sort=playDate", request.full_url)
        self.assertIn("_order=DESC", request.full_url)
        self.assertIn("_filters=%7B%22missing%22%3A+%22false%22%7D", request.full_url)
        self.assertEqual(request.get_header("X-nd-authorization"), "Bearer T")
        for status, reason in ((401, "session"), (500, "http_500")):
            with self.assertRaises(Unavailable) as caught:
                Navidrome("http://nd", "/music", self.Opener(status=status)).songs({"token": "T"})
            self.assertEqual(caught.exception.reason, reason)

    def test_albums_ask_for_the_newest_additions_without_deleted_ones(self):
        opener = self.Opener(body=b"[]")
        Navidrome("http://nd", "/music", opener).albums({"token": "T"})
        url = opener.seen[0].full_url
        self.assertIn("/music/api/album?", url)
        self.assertIn("_sort=recently_added", url)
        self.assertIn("_filters=%7B%22missing%22%3A+%22false%22%7D", url)

    def test_the_cover_is_signed_with_the_salt_and_token_not_the_password(self):
        opener = self.Opener(body=b"IMG", headers={"Content-Type": "image/png"})
        kind, data = Navidrome("http://nd", "/music", opener).cover(
            {"user": "ann", "salt": "S", "sonic": "H"}, "al1")
        self.assertEqual((kind, data), ("image/png", b"IMG"))
        url = opener.seen[0].full_url
        self.assertIn("/music/rest/getCoverArt?", url)
        for part in ("id=al-al1", "u=ann", "t=H", "s=S"):
            self.assertIn(part, url)
        self.assertNotIn("pw", url)


class SetterTests(unittest.TestCase):
    def test_merge_adds_replaces_and_removes_one_person_in_one_line(self):
        text = setter.merge("", "ann@example.com", "ann", "pw")
        self.assertEqual(json.loads(text), {"ann@example.com": {"username": "ann", "password": "pw"}})
        self.assertEqual(text.count("\n"), 1)
        text = setter.merge(text, "bob@example.com", "bob", "pw2")
        text = setter.merge(text, "ann@example.com", "", "")
        self.assertEqual(list(json.loads(text)), ["bob@example.com"])

    def test_it_checks_the_navidrome_music_address_and_writes_the_jukebox_credential(self):
        self.assertEqual(setter.JUKEBOX, "http://172.18.0.1:4533/music")
        self.assertTrue(setter.PATH.endswith("/jukebox-accounts"))


class JukeboxStyleTests(unittest.TestCase):
    def test_names_are_bold_and_a_short_row_is_centred(self):
        css = (ROOT / "static/css/style.css").read_text(encoding="utf-8")
        self.assertIn(".dashboard-home-jukebox-name {\n  --dashboard-home-text-weight: var(--dashboard-bold-weight);\n}", css)
        self.assertIn(".dashboard-home-row.is-short {\n  justify-content: center;", css)

    def test_it_is_spaced_like_the_other_cards(self):
        css = (ROOT / "static/css/style.css").read_text(encoding="utf-8")
        self.assertIn(".dashboard-home-jukebox-name {\n  margin-block-start: calc(var(--inner-space) * .7);", css)
        self.assertIn(".dashboard-home-nowplaying-head + .dashboard-home-paged {\n  margin-block-start: var(--outer-space);", css)


if __name__ == "__main__":
    unittest.main()
