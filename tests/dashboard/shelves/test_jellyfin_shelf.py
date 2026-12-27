import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
import unittest

from flask import Flask

from server_core.credentials import CredentialMissingError
from subsystems.media import jellyfin_shelf as shelf_module
from subsystems.media.jellyfin_shelf import (
    JellyfinShelf,
    clean_item_id,
    map_resume_item,
    quality_badges,
    sound_badges,
    normalize_base_url,
    register_jellyfin_shelf_routes,
)
from subsystems.security.security_routes import request_policy

MOVIE_ID = "a" * 32
EPISODE_ID = "b" * 32
SERIES_ID = "c" * 32
USER_ID = "d" * 32
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 32
PASSWORD = "correct horse battery staple"

RESUME = {
    "Items": [
        {
            "Id": MOVIE_ID,
            "Name": "Nosferatu",
            "Type": "Movie",
            "ProductionYear": 1922,
            "Overview": "  A vampire comes to town.  ",
            "ImageTags": {"Primary": "tagmovie"},
            "RunTimeTicks": 100 * 600_000_000,
            "UserData": {"PlaybackPositionTicks": 25 * 600_000_000},
        },
        {
            "Id": EPISODE_ID,
            "Name": "The Pilot",
            "Type": "Episode",
            "SeriesName": "Some Series",
            "SeriesId": SERIES_ID,
            "SeriesPrimaryImageTag": "tagseries",
            "ParentIndexNumber": 2,
            "IndexNumber": 5,
            "RunTimeTicks": 50 * 600_000_000,
            "UserData": {
                "PlaybackPositionTicks": 10 * 600_000_000,
                "PlayedPercentage": 20.0,
            },
        },
        {"Id": "not-an-id", "Name": "Bad", "Type": "Movie"},
        "not a dict",
    ]
}


class FakeJellyfin:
    def __init__(self):
        self.requests = []
        self.reject_next_token = False
        self.redirect = False
        self.image_type = "image/png"
        self.auth_headers = []
        self.posted = []
        self.titles = [{"Id": SERIES_ID, "Name": "Some Series", "Type": "Series",
                        "ProductionYear": 2001, "ImageTags": {"Primary": "tagseries"}}]
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _send(self, status, body=b"", content_type="application/json", headers=None):
                self.send_response(status)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(body)))

                for key, value in (headers or {}).items():
                    self.send_header(key, value)

                self.end_headers()
                self.wfile.write(body)

            def do_POST(self):
                length = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(length) or b"{}")
                owner.requests.append(("POST", self.path))
                owner.auth_headers.append(self.headers.get("Authorization"))

                if owner.redirect:
                    return self._send(302, headers={"Location": "http://127.0.0.1:9/x"})

                if self.path.startswith("/UserItems/") and "/UserData" in self.path:
                    owner.posted.append((self.path, body))

                    if not (self.headers.get("Authorization") or "").count("Token="):
                        return self._send(401)

                    return self._send(200, b"{}")

                if body.get("Pw") != PASSWORD:
                    return self._send(401)

                self._send(200, json.dumps({
                    "AccessToken": "token-%d" % len(owner.requests),
                    "User": {"Id": USER_ID},
                }).encode())

            def do_GET(self):
                owner.requests.append(("GET", self.path))
                owner.auth_headers.append(self.headers.get("Authorization"))

                if owner.reject_next_token:
                    owner.reject_next_token = False
                    return self._send(401)

                if self.path.startswith("/Users/%s/Items/Resume" % USER_ID):
                    return self._send(200, json.dumps(RESUME).encode())

                if self.path.startswith(("/Items?", "/Shows/NextUp?")):
                    if owner.titles is None:
                        return self._send(500)

                    return self._send(200, json.dumps({"Items": owner.titles}).encode())

                if "/Images/Primary" in self.path or "/Images/Backdrop/" in self.path:
                    return self._send(200, PNG, owner.image_type)

                self._send(404)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.url = "http://127.0.0.1:%d" % self.server.server_address[1]

    def count(self, method, needle=""):
        return sum(1 for m, p in self.requests if m == method and needle in p)

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def credentials(name):
    return {"jellyfin-username": "household", "jellyfin-password": PASSWORD}[name]


class ShelfTestCase(unittest.TestCase):
    def setUp(self):
        self.fake = FakeJellyfin()
        self.addCleanup(self.fake.close)
        self.clock = Clock()

    def shelf(self, read_credentials=credentials, url=None):
        return JellyfinShelf(
            self.fake.url if url is None else url,
            read_credentials=read_credentials,
            clock=self.clock,
        )


FILM = {
    "Id": MOVIE_ID,
    "Name": "Blade Runner 2049",
    "Type": "Movie",
    "ProductionYear": 2017,
    "Genres": ["Science Fiction", "Drama", "", "Thriller", "Mystery", "Action"],
    "OfficialRating": "  R ",
    "CommunityRating": 8.04,
    "People": [
        {"Name": "Denis Villeneuve", "Type": "Director"},
        {"Name": "Ryan Gosling", "Type": "Actor"},
        {"Name": "Harrison Ford", "Type": "Actor"},
        {"Name": "Ryan Gosling", "Type": "Actor"},
        {"Name": "Hampton Fancher", "Type": "Writer"},
        "not a dict",
        {"Name": "Ana de Armas", "Type": "Actor"},
        {"Name": "Sylvia Hoeks", "Type": "Actor"},
        {"Name": "Robin Wright", "Type": "Actor"},
        {"Name": "Jared Leto", "Type": "Actor"},
    ],
    "MediaStreams": [
        {"Type": "Video", "Width": 3840, "Height": 1608, "VideoRangeType": "DOVIWithHDR10"},
        {"Type": "Audio", "Codec": "ac3", "Channels": 2, "IsDefault": False},
        {"Type": "Audio", "Codec": "eac3", "Channels": 8, "IsDefault": True, "AudioSpatialFormat": "DolbyAtmos"},
    ],
}


class DetailFieldTests(unittest.TestCase):
    def test_a_film_carries_genres_rating_credits_and_quality(self):
        item = map_resume_item(FILM)
        self.assertEqual(item["genres"], ["Science Fiction", "Drama", "Thriller", "Mystery"])
        self.assertEqual(item["rating"], "R")
        self.assertEqual(item["score"], 8.0)
        self.assertEqual(item["directors"], ["Denis Villeneuve"])
        self.assertEqual(item["cast"], ["Ryan Gosling", "Harrison Ford", "Ana de Armas", "Sylvia Hoeks", "Robin Wright"])
        self.assertEqual(item["quality"], ["4K", "Dolby Vision", "HDR10", "Dolby Atmos", "7.1"])
        self.assertEqual(item["sound"], ["Dolby Atmos", "7.1"])

    def test_a_favourite_is_marked(self):
        self.assertIs(map_resume_item({**FILM, "UserData": {"IsFavorite": True}})["favorite"], True)
        self.assertIs(map_resume_item(FILM)["favorite"], False)

    def test_a_title_without_details_has_empty_ones(self):
        item = map_resume_item({"Id": MOVIE_ID, "Name": "X", "Type": "Movie"})
        self.assertEqual(
            (item["genres"], item["rating"], item["score"], item["directors"], item["cast"], item["quality"]),
            ([], "", None, [], [], []),
        )

    def test_odd_detail_values_are_ignored(self):
        item = map_resume_item({
            "Id": MOVIE_ID, "Name": "X", "Type": "Movie", "Genres": "Drama", "People": "x",
            "MediaStreams": [None, {"Type": "Video"}], "CommunityRating": True, "OfficialRating": "x" * 99,
        })
        self.assertEqual((item["genres"], item["cast"], item["quality"], item["score"]), ([], [], [], None))
        self.assertEqual(len(item["rating"]), shelf_module.RATING_MAX_CHARS)

    def test_quality_labels(self):
        video = lambda **k: {"Type": "Video", **k}
        audio = lambda **k: {"Type": "Audio", **k}
        self.assertEqual(quality_badges([video(Width=1920, Height=800, VideoRangeType="SDR"), audio(Codec="ac3", Channels=6)]),
                         ["1080p", "Dolby Digital", "5.1"])
        self.assertEqual(quality_badges([video(Width=1280, Height=720, VideoRangeType="HDR10Plus")]), ["720p", "HDR10+"])
        self.assertEqual(quality_badges([video(VideoRangeType="HLG"), audio(Codec="truehd", Channels=8)]),
                         ["HLG", "Dolby TrueHD", "7.1"])
        self.assertEqual(quality_badges([audio(Codec="aac", Channels=2)]), ["2.0"])
        self.assertEqual(quality_badges(None), [])
        self.assertEqual(sound_badges([video(Width=1920, Height=800), audio(Codec="ac3", Channels=6)]), ["Dolby Digital", "5.1"])
        self.assertEqual(sound_badges([video(Width=1920, Height=800)]), [])
        self.assertEqual(sound_badges(None), [])

    def test_resume_request_asks_for_the_detail_fields(self):
        fake = FakeJellyfin()
        self.addCleanup(fake.close)
        JellyfinShelf(fake.url, read_credentials=credentials, clock=Clock()).continue_watching()
        resume = [p for m, p in fake.requests if m == "GET" and "/Items/Resume" in p][0]

        for field in ("Genres", "People", "OfficialRating", "CommunityRating", "MediaStreams"):
            self.assertIn(field, resume)


class ContinueWatchingTests(ShelfTestCase):
    def test_maps_movies_and_episodes_and_drops_bad_items(self):
        result = self.shelf().continue_watching()

        self.assertTrue(result["available"])
        self.assertEqual(len(result["items"]), 2)
        movie, episode = result["items"]
        self.assertEqual(movie["title"], "Nosferatu")
        self.assertEqual(movie["subtitle"], "1922")
        self.assertEqual(movie["percent"], 25)
        self.assertEqual(movie["minutes_left"], 75)
        self.assertEqual(
            movie["image"],
            "/api/shelves/jellyfin/image/%s?tag=tagmovie" % MOVIE_ID,
        )
        self.assertEqual(episode["title"], "Some Series")
        self.assertEqual(episode["subtitle"], "S2E5 · The Pilot")
        self.assertEqual(episode["percent"], 20)
        self.assertIn(SERIES_ID, episode["image"])

    def test_movie_carries_year_overview_and_runtime(self):
        movie, episode = self.shelf().continue_watching()["items"]
        self.assertEqual(movie["year"], 1922)
        self.assertEqual(movie["overview"], "A vampire comes to town.")
        self.assertEqual(movie["runtime_minutes"], 100)
        self.assertIsNone(episode["year"])
        self.assertEqual(episode["overview"], "")
        self.assertEqual(episode["runtime_minutes"], 50)

    def test_overview_is_capped(self):
        item = map_resume_item({
            "Id": MOVIE_ID, "Name": "X", "Type": "Movie",
            "Overview": "w" * 5000,
        })
        self.assertEqual(len(item["overview"]), shelf_module.OVERVIEW_MAX_CHARS)

    def test_resume_request_asks_for_overview(self):
        self.shelf().continue_watching()
        resume = [p for m, p in self.fake.requests if m == "GET" and "/Items/Resume" in p][0]
        self.assertIn("Overview", resume)

    def test_results_are_cached_for_thirty_seconds(self):
        shelf = self.shelf()
        shelf.continue_watching()
        self.clock.now += 29
        shelf.continue_watching()
        self.assertEqual(self.fake.count("GET", "/Items/Resume"), 1)
        self.clock.now += 2
        shelf.continue_watching()
        self.assertEqual(self.fake.count("GET", "/Items/Resume"), 2)
        self.assertEqual(self.fake.count("POST"), 1)

    def test_expired_token_signs_in_again_once(self):
        shelf = self.shelf()
        shelf.continue_watching()
        self.clock.now += 40
        self.fake.reject_next_token = True
        result = shelf.continue_watching()
        self.assertTrue(result["available"])
        self.assertEqual(self.fake.count("POST"), 2)

    def test_wrong_password_is_unavailable_without_leaking_it(self):
        shelf = self.shelf(
            read_credentials=lambda name: "x" if name.endswith("username") else "wrong-password"
        )
        result = shelf.continue_watching()
        self.assertFalse(result["available"])
        self.assertNotIn("wrong-password", json.dumps(result))
        self.assertEqual(self.fake.count("GET"), 0)

    def test_missing_credentials_never_touch_the_network(self):
        def missing(name):
            raise CredentialMissingError("Credential is missing")

        result = self.shelf(read_credentials=missing).continue_watching()
        self.assertEqual(result["reason"], "credentials_missing")
        self.assertEqual(self.fake.requests, [])

    def test_not_configured_makes_no_requests(self):
        result = self.shelf(url="").continue_watching()
        self.assertEqual(result["reason"], "not_configured")
        self.assertEqual(self.fake.requests, [])

    def test_unreachable_server_is_unavailable(self):
        self.fake.close()
        result = self.shelf().continue_watching()
        self.assertFalse(result["available"])
        self.assertEqual(result["reason"], "unavailable")

    def test_failure_is_cached_so_a_down_server_is_not_hammered(self):
        self.fake.close()
        shelf = self.shelf()
        shelf.continue_watching()
        calls = []
        shelf._opener = type("O", (), {"open": lambda *a, **k: calls.append(1)})()
        shelf.continue_watching()
        self.assertEqual(calls, [])

    def test_redirects_are_not_followed(self):
        self.fake.redirect = True
        result = self.shelf().continue_watching()
        self.assertFalse(result["available"])
        self.assertEqual(self.fake.count("POST"), 1)


class AddedAndSearchTests(ShelfTestCase):
    def test_the_card_carries_the_newest_films_and_series(self):
        result = self.shelf().continue_watching()
        self.assertEqual([item["title"] for item in result["added"]], ["Some Series"])
        self.assertIn("tag=tagseries", result["added"][0]["image"])
        (path,) = [p for m, p in self.fake.requests if p.startswith("/Items?")]
        self.assertIn("sortBy=DateCreated&sortOrder=Descending", path)
        self.assertIn("includeItemTypes=Movie%2CSeries", path)

    def test_a_failed_newest_list_leaves_continue_watching(self):
        self.fake.titles = None
        result = self.shelf().continue_watching()
        self.assertEqual((result["available"], len(result["items"]), result["added"]), (True, 2, []))

    def test_search_matches_whole_words_only_and_sends_nothing_typed_to_jellyfin(self):
        self.fake.titles = [
            {"Id": "a" * 32, "Name": "Sweet Home Alabama", "Type": "Movie", "Overview": "A clownish plan."},
            {"Id": "b" * 32, "Name": "Heist", "Type": "Series", "ProductionYear": 2001,
             "People": [{"Name": "Al Gordon", "Type": "Director"}]},
            {"Id": "c" * 32, "Name": "Amélie's Clown", "Type": "Movie", "Studios": [{"Name": "Gaumont"}],
             "Tags": ["paris"]},
        ]
        shelf = self.shelf()
        shelf._memberships = lambda *args, **kwargs: {}
        titles = lambda text: [item["title"] for item in shelf.search(text)["items"]]
        self.assertEqual(titles("al"), ["Heist"])
        self.assertEqual(titles("  AL   gordon "), ["Heist"])
        self.assertEqual(titles("clown"), ["Amélie's Clown"])
        self.assertEqual(titles("clow"), [])
        self.assertEqual(titles("amelie paris gaumont"), ["Amélie's Clown"])
        self.assertEqual(titles("amelies"), ["Amélie's Clown"])
        self.assertEqual(titles("2001"), ["Heist"])
        self.assertEqual(titles("  "), [])
        self.assertEqual(self.fake.count("GET", "searchTerm"), 0)

    def test_a_search_that_cannot_read_jellyfin_is_unavailable(self):
        self.fake.titles = None
        self.assertFalse(self.shelf().search("x")["available"])

    def test_a_title_match_comes_before_a_match_elsewhere(self):
        self.fake.titles = [
            {"Id": "a" * 32, "Name": "Alpha", "Type": "Movie", "Overview": "A tide comes in."},
            {"Id": "b" * 32, "Name": "Tide", "Type": "Movie"},
        ]
        shelf = self.shelf()
        shelf._memberships = lambda *args, **kwargs: {}
        self.assertEqual([item["title"] for item in shelf.search("tide")["items"]], ["Tide", "Alpha"])


class MoviesTests(ShelfTestCase):
    def setUp(self):
        super().setUp()
        self.fake.titles = [
            {"Id": MOVIE_ID, "Name": "Nosferatu", "Type": "Movie", "ProductionYear": 1922,
             "Genres": ["Horror", "Fantasy"], "ImageTags": {"Primary": "tagmovie"}, "Overview": "Long text."},
        ]

    def test_lists_films_with_what_the_filters_need_and_no_more(self):
        self.fake.titles[0]["People"] = [
            {"Id": SERIES_ID, "Name": "F. W. Murnau", "Type": "Director", "PrimaryImageTag": "face"},
            {"Name": "Max Schreck", "Type": "Actor"},
        ]
        result = self.shelf().movies()
        self.assertTrue(result["available"])
        (film,) = result["items"]
        self.assertEqual(set(film), {*shelf_module.TITLE_KEYS, "unwatched", "shelves", "playlists"})
        self.assertEqual((film["directors"], film["cast"], film["unwatched"]),
                         (["F. W. Murnau"], ["Max Schreck"], True))
        self.assertEqual(result["people"], {
            "F. W. Murnau": "/api/shelves/jellyfin/image/%s?tag=face" % SERIES_ID})
        self.assertEqual((film["title"], film["year"], film["genres"]), ("Nosferatu", 1922, ["Horror", "Fantasy"]))
        self.assertIs(film["favorite"], False)
        (path,) = [p for m, p in self.fake.requests if "startIndex=0" in p]
        self.assertIn("includeItemTypes=Movie%2CSeries&", path)
        self.assertIn("fields=ProductionYear%2CGenres%2CPeople%2COverview", path)
        self.assertIn("limit=%d" % shelf_module.LIBRARY_PAGE, path)

    def test_the_filters_get_every_genre_jellyfin_gives_a_film(self):
        genres = ["Horror", "Fantasy", "Drama", "Mystery", "Thriller", "Silent"]
        self.fake.titles[0]["Genres"] = genres
        (film,) = self.shelf().movies()["items"]
        self.assertEqual(film["genres"], genres)

    def test_the_list_is_kept_for_five_minutes(self):
        shelf = self.shelf()
        shelf.movies()
        self.clock.now += shelf_module.LIBRARY_CACHE_SECONDS - 1
        shelf.movies()
        self.assertEqual(self.fake.count("GET", "startIndex=0"), 1)
        self.clock.now += 2
        shelf.movies()
        self.assertEqual(self.fake.count("GET", "startIndex=0"), 2)

    def test_a_long_library_is_read_a_page_at_a_time(self):
        self.fake.titles = self.fake.titles * shelf_module.LIBRARY_PAGE
        self.shelf().movies()
        self.assertEqual(self.fake.count("GET", "startIndex="), shelf_module.INDEX_LIMIT // shelf_module.LIBRARY_PAGE)

    def test_films_carry_the_shelves_and_video_playlists_that_hold_them(self):
        shelf = self.shelf()

        def raw(extra, limit, endpoint="/Items", max_bytes=0):
            kind = extra.get("includeItemTypes")

            if kind == "BoxSet":
                return [{"Id": "a" * 32, "Name": "Heists"}]
            if kind == "Playlist":
                return [{"Id": "b" * 32, "Name": "Friday"}, {"Id": "c" * 32, "Name": "Songs", "MediaType": "Audio"}]
            self.assertNotIn("c" * 32, endpoint)
            return self.fake.titles

        shelf._raw_items = raw
        (film,) = shelf.movies()["items"]
        self.assertEqual((film["shelves"], film["playlists"]), (["Heists"], ["Friday"]))

    def test_a_failure_is_unavailable_and_is_not_kept(self):
        self.fake.titles = None
        shelf = self.shelf()
        self.assertFalse(shelf.movies()["available"])
        self.fake.titles = []
        self.assertTrue(shelf.movies()["available"])

    def test_one_film_comes_with_its_details(self):
        self.fake.titles[0]["People"] = [{"Name": "Max Schreck", "Type": "Actor"}]
        result = self.shelf().film(MOVIE_ID)
        self.assertTrue(result["available"])
        self.assertEqual(result["item"]["title"], "Nosferatu")
        self.assertEqual(result["item"]["cast"], ["Max Schreck"])
        (path,) = [p for m, p in self.fake.requests if p.startswith("/Items?")]
        self.assertIn("ids=" + MOVIE_ID, path)

    def test_a_bad_film_id_is_not_asked_for(self):
        self.assertIsNone(self.shelf().film("../etc"))
        self.assertEqual(self.fake.count("GET", "/Items?"), 0)

    def test_film_not_configured_is_unavailable(self):
        self.assertFalse(self.shelf(url="").film(MOVIE_ID)["available"])

    def test_not_configured_makes_no_requests(self):
        result = self.shelf(url="").movies()
        self.assertEqual((result["available"], result["reason"], result["items"]), (False, "not_configured", []))
        self.assertEqual(self.fake.requests, [])


class ImageTests(ShelfTestCase):
    def test_poster_is_proxied_with_token_and_cached(self):
        shelf = self.shelf()
        shelf.continue_watching()
        first = shelf.image(MOVIE_ID, "tagmovie")
        second = shelf.image(MOVIE_ID, "tagmovie")
        self.assertEqual(first, (PNG, "image/png"))
        self.assertEqual(first, second)
        self.assertEqual(self.fake.count("GET", "/Images/Primary"), 1)
        self.assertIn('Token="token-', self.fake.auth_headers[-1] or "")

    def test_invalid_id_or_tag_makes_no_request(self):
        shelf = self.shelf()
        for item_id, tag in (("../x", "t"), (MOVIE_ID, "a/b"), (MOVIE_ID, ""), ("", "t")):
            self.assertIsNone(shelf.image(item_id, tag))
        self.assertEqual(self.fake.requests, [])

    def test_non_image_content_type_is_refused(self):
        self.fake.image_type = "text/html"
        self.assertIsNone(self.shelf().image(MOVIE_ID, "tagmovie"))

    def test_a_title_lists_its_backdrops_and_an_episode_its_series(self):
        address = "/api/shelves/jellyfin/backdrop/%s?tag=%s&index=%d"
        movie = map_resume_item({**FILM, "Id": MOVIE_ID, "BackdropImageTags": ["one", "two"]})
        self.assertEqual(movie["backdrops"], [address % (MOVIE_ID, "one", 0), address % (MOVIE_ID, "two", 1)])
        episode = map_resume_item({**RESUME["Items"][1], "ParentBackdropItemId": SERIES_ID,
                                   "ParentBackdropImageTags": ["one"]})
        self.assertEqual(episode["backdrops"], [address % (SERIES_ID, "one", 0)])
        self.assertEqual(map_resume_item(FILM)["backdrops"], [])
        many = map_resume_item({**FILM, "BackdropImageTags": ["t%d" % n for n in range(9)]})
        self.assertEqual(len(many["backdrops"]), shelf_module.BACKDROP_LIMIT)

    def test_each_backdrop_is_asked_for_by_its_number(self):
        shelf = self.shelf()
        self.assertIsNotNone(shelf.backdrop(MOVIE_ID, "two", 1))
        self.assertTrue(any("/Images/Backdrop/1?" in path for _, path in self.fake.requests))
        self.assertIsNone(shelf.backdrop(MOVIE_ID, "two", shelf_module.BACKDROP_LIMIT))

    def test_backdrop_is_proxied_large_and_kept_apart_from_posters(self):
        shelf = self.shelf()
        self.assertEqual(shelf.backdrop(MOVIE_ID, "tagback"), (PNG, "image/png"))
        self.assertEqual(shelf.backdrop(MOVIE_ID, "tagback"), (PNG, "image/png"))
        asked = [path for _, path in self.fake.requests if "/Images/Backdrop/0?" in path]
        self.assertEqual(len(asked), 1)
        self.assertIn("maxWidth=1920", asked[0])
        self.assertEqual((len(shelf._backdrops), len(shelf._images)), (1, 0))

    def test_image_cache_is_bounded(self):
        shelf = self.shelf()
        for index in range(shelf_module.IMAGE_CACHE_ENTRIES + 5):
            shelf.image("%032x" % index, "t")
        self.assertEqual(len(shelf._images), shelf_module.IMAGE_CACHE_ENTRIES)


class ResetProgressTests(ShelfTestCase):
    def test_resets_position_for_a_listed_title_and_refreshes_the_list(self):
        shelf = self.shelf()
        shelf.continue_watching()
        self.assertEqual(shelf.reset_progress(MOVIE_ID), "ok")
        path, body = self.fake.posted[0]
        self.assertEqual(path, "/UserItems/%s/UserData?userId=%s" % (MOVIE_ID, USER_ID))
        self.assertEqual(body, {"PlaybackPositionTicks": 0})
        # The cached list is dropped, so the next read asks Jellyfin again.
        resumes = self.fake.count("GET", "/Items/Resume")
        shelf.continue_watching()
        self.assertEqual(self.fake.count("GET", "/Items/Resume"), resumes + 1)

    def test_a_title_not_on_the_list_is_never_written(self):
        shelf = self.shelf()
        self.assertEqual(shelf.reset_progress("e" * 32), "not_found")
        self.assertEqual(shelf.reset_progress("nope"), "not_found")
        self.assertEqual(self.fake.posted, [])

    def test_unconfigured_or_down_server_writes_nothing(self):
        self.assertEqual(self.shelf(url="").reset_progress(MOVIE_ID), "not_found")
        self.assertEqual(self.shelf(read_credentials=lambda name: "").reset_progress(MOVIE_ID), "unavailable")
        self.assertEqual(self.fake.posted, [])


class HelperTests(unittest.TestCase):
    def test_base_url_accepts_only_plain_origins(self):
        self.assertEqual(normalize_base_url("http://127.0.0.1:8096/"), "http://127.0.0.1:8096")
        self.assertEqual(normalize_base_url("https://jf.lan"), "https://jf.lan")
        for bad in ("", "ftp://x", "http://u:p@x", "http://x/web", "http://x?a=1", "http://x#f", "x", "http://x:notaport"):
            self.assertEqual(normalize_base_url(bad), "", bad)

    def test_item_ids_are_32_hex(self):
        self.assertEqual(clean_item_id("A" * 8 + "-" + "b" * 24), "a" * 8 + "b" * 24)
        self.assertEqual(clean_item_id("nope"), "")
        self.assertEqual(clean_item_id(None), "")

    def test_percent_is_clamped_and_computed_from_ticks(self):
        item = map_resume_item({
            "Id": MOVIE_ID, "Name": "X", "Type": "Movie",
            "RunTimeTicks": 100, "UserData": {"PlaybackPositionTicks": 500},
        })
        self.assertEqual(item["percent"], 100)
        self.assertIsNone(item["minutes_left"])


class RouteTests(ShelfTestCase):
    def client(self):
        app = Flask(__name__)
        register_jellyfin_shelf_routes(app, {"shelf": self.shelf()})
        return app.test_client()

    def test_routes_require_dashboard_authentication(self):
        for path in (
            "/api/shelves/jellyfin/continue",
            "/api/shelves/jellyfin/movies",
            "/api/shelves/jellyfin/image/" + MOVIE_ID,
            "/api/shelves/jellyfin/backdrop/" + MOVIE_ID,
        ):
            self.assertEqual(request_policy("GET", path), "dashboard", path)

    def test_continue_route_returns_items(self):
        response = self.client().get("/api/shelves/jellyfin/continue")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.get_json()["available"])

    def test_movies_route_returns_films(self):
        response = self.client().get("/api/shelves/jellyfin/movies")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.get_json()["available"])

    def test_reset_route_is_dashboard_only_post(self):
        path = "/api/shelves/jellyfin/progress/%s/reset" % MOVIE_ID
        self.assertEqual(request_policy("POST", path), "dashboard")
        client = self.client()
        self.assertEqual(client.get(path).status_code, 405)

    def test_reset_route_outcomes(self):
        client = self.client()
        ok = client.post("/api/shelves/jellyfin/progress/%s/reset" % MOVIE_ID)
        self.assertEqual((ok.status_code, ok.get_json()), (200, {"ok": True}))
        missing = client.post("/api/shelves/jellyfin/progress/%s/reset" % ("e" * 32))
        self.assertEqual(missing.status_code, 404)

    def test_image_route_serves_image_and_404s_bad_input(self):
        client = self.client()
        client.get("/api/shelves/jellyfin/continue")
        good = client.get("/api/shelves/jellyfin/image/%s?tag=tagmovie" % MOVIE_ID)
        self.assertEqual((good.status_code, good.mimetype), (200, "image/png"))
        self.assertEqual(client.get("/api/shelves/jellyfin/image/%s?tag=" % MOVIE_ID).status_code, 404)
        self.assertEqual(client.get("/api/shelves/jellyfin/image/zzz?tag=t").status_code, 404)


class ExtraListTests(unittest.TestCase):
    def setUp(self):
        self.jellyfin = FakeJellyfin()
        self.addCleanup(self.jellyfin.server.server_close)
        self.addCleanup(self.jellyfin.server.shutdown)
        self.shelf = JellyfinShelf(
            self.jellyfin.url, read_credentials=lambda name: PASSWORD if "password" in name else "viewer"
        )

    def test_only_the_lists_asked_for_are_read(self):
        self.assertNotIn("more", self.shelf.card())
        self.assertEqual(self.jellyfin.count("GET", "/Shows/NextUp"), 0)
        more = self.shelf.card(("next", "fav", "collections"))["more"]
        self.assertEqual(sorted(more), ["collections", "fav", "next"])
        self.assertEqual(more["next"][0]["title"], "Some Series")
        asked = [path for method, path in self.jellyfin.requests if method == "GET"]
        self.assertTrue(any(p.startswith("/Shows/NextUp?userId=" + USER_ID) for p in asked))
        self.assertTrue(any("filters=IsFavorite" in p for p in asked))
        self.assertTrue(any("includeItemTypes=BoxSet" in p for p in asked))

    def test_music_playlists_are_left_to_jukebox(self):
        self.jellyfin.titles = [
            {"Id": MOVIE_ID, "Name": "Film night", "Type": "Playlist", "MediaType": "Video"},
            {"Id": SERIES_ID, "Name": "Road songs", "Type": "Playlist", "MediaType": "Audio"},
        ]
        more = self.shelf.card(("playlists",))["more"]
        self.assertEqual([item["title"] for item in more["playlists"]], ["Film night"])



if __name__ == "__main__":
    unittest.main()
