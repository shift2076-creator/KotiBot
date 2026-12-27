import importlib.util
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from flask import Flask

from server_core.credentials import read_text_credential
from subsystems.media.arcade_shelf import (
    ACCOUNTS_CREDENTIAL, ArcadeShelf, RetroAssembly, Unavailable, fetch_image, map_game,
    register_arcade_shelf_routes, thumbnail_urls, _ImageRedirect, closest_name, fetch_listing,
    page_data_roms, ADDED_PATH)
from subsystems.media.calibre_shelf import parse_accounts

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location(
    "set_arcade_account", ROOT / "deploy/stack/kotibot/set_arcade_account.py")
setter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(setter)

ACCOUNTS = {"ann@example.com": ("ann", "pw-a"), "bob@example.com": ("bob", "pw-b")}
# 2026-12-06T12:00:00Z in milliseconds, as RetroAssembly's aggregate returns it.
PLAYED = 1796558400000


def rom(number, name, platform="atari5200", art="roms/atari5200/art.png", played=PLAYED):
    return {"id": f"rom{number}", "gameName": name, "platform": platform, "fileName": f"{name}.bin",
            "gameBoxartFileIds": art, "lastLaunched": played, "core": "x", "count": 3, "isFavorite": False}


class FakeWeb:
    def __init__(self):
        self.calls = []
        self.fail = None
        self.history = {"ann": [rom(1, "Missile Command")], "bob": [rom(2, "Super Metroid", "snes", None)]}
        self.valid = {}
        self.newest = []
        self.found = []

    def sign_in(self, account):
        self.calls.append(("sign_in", account[0]))

        if self.fail == "sign_in":
            raise Unavailable("sign_in")

        token = f"tok-{account[0]}-{len([c for c in self.calls if c[0] == 'sign_in'])}"
        self.valid[account[0]] = token

        return token

    def get(self, token, path, max_bytes=0):
        user = token.split("-")[1]
        self.calls.append(("get", path, user))

        if self.fail in ("network", "http_500"):
            raise Unavailable(self.fail)

        if self.valid.get(user) != token:
            raise Unavailable("session")

        if path.startswith("/api/v1/launch_records"):
            return "application/json", json.dumps({"pagination": {}, "roms": self.history[user]}).encode()

        if path == ADDED_PATH:
            if self.newest is None:
                raise Unavailable("http_404")

            return "text/x-script", page_data(self.newest)

        if path == "/library/favorites.data":
            return "text/x-script", page_data([rom(9, "Pitfall")], "routes/library-favorites")

        if path.startswith("/api/v1/roms/search"):
            return "application/json", json.dumps({"roms": self.found}).encode()

        if path.startswith("/api/v1/files/"):
            return "image/png", f"PNG-{user}".encode()

        raise Unavailable("http_404")


class ArcadeShelfTests(unittest.TestCase):
    def setUp(self):
        self.now = 1000.0
        self.web = FakeWeb()
        self.image_calls = []
        self.listing_calls = []
        self.listings = {}
        self.images = {}
        self.shelf = ArcadeShelf("http://arcade:8000", accounts=lambda: ACCOUNTS, web=self.web,
                                 clock=lambda: self.now, image=self.fetch, listing=self.list_folder)

    def list_folder(self, url):
        self.listing_calls.append(url)

        return self.listings.get(url)

    def fetch(self, url):
        self.image_calls.append(url)

        return self.images.get(url)

    def test_each_person_sees_only_their_own_last_game(self):
        ann = self.shelf.card("Ann@Example.com")
        bob = self.shelf.card("bob@example.com")
        self.assertEqual(ann["games"], [{
            "id": "rom1", "title": "Missile Command", "platform": "Atari 5200",
            "playedAt": "2026-12-06T12:00:00Z", "cover": "/api/shelves/arcade/cover/rom1",
            "path": "/library/platform/atari5200/rom/Missile%20Command.bin"}])
        self.assertEqual(bob["games"][0]["title"], "Super Metroid")
        self.assertEqual(bob["games"][0]["platform"], "SNES")
        # No art of its own, but a console with public thumbnails.
        self.assertEqual(bob["games"][0]["cover"], "/api/shelves/arcade/cover/rom2")
        self.assertNotIn("pw-a", json.dumps(ann))
        self.assertNotIn("roms/atari5200", json.dumps(ann))

    def test_recent_games_are_listed_newest_first_and_each_has_its_own_cover(self):
        self.web.history["ann"] = [rom(1, "Missile Command"), rom(3, "Joust"), {"id": "../x"}]
        card = self.shelf.card("ann@example.com")
        self.assertEqual([g["id"] for g in card["games"]], ["rom1", "rom3"])
        self.assertIn("/api/v1/launch_records?page=1&page_size=12", [c[1] for c in self.web.calls if c[0] == "get"])
        self.assertIsNotNone(self.shelf.cover("ann@example.com", "rom3"))

    def test_no_sign_in_means_no_card_and_no_calls(self):
        self.assertEqual(self.shelf.card("eve@example.com"), {"ok": True, "available": False})
        self.assertEqual(self.shelf.card(""), {"ok": True, "available": False})
        self.assertEqual(self.web.calls, [])

    def test_a_person_with_no_history_gets_a_card_with_no_game(self):
        self.web.history["ann"] = []
        self.assertEqual(self.shelf.card("ann@example.com"), {"ok": True, "available": True, "games": [], "added": [], "seed": mock.ANY})

    def test_one_sign_in_serves_later_reads_and_an_ended_session_signs_in_again(self):
        self.shelf.card("ann@example.com")
        self.now += 31
        self.shelf.card("ann@example.com")
        self.assertEqual([c for c in self.web.calls if c[0] == "sign_in"], [("sign_in", "ann")])
        self.web.valid["ann"] = "something-else"
        self.now += 31
        self.assertTrue(self.shelf.card("ann@example.com")["available"])
        self.assertEqual(len([c for c in self.web.calls if c[0] == "sign_in"]), 2)

    def test_the_card_carries_a_fixed_seed_that_is_per_person_and_never_made_from_the_password(self):
        ann = self.shelf.card("ann@example.com")
        bob = self.shelf.card("bob@example.com")
        self.assertRegex(ann["seed"], r"^[0-9a-f]{8}$")
        self.assertNotEqual(ann["seed"], bob["seed"])
        other = ArcadeShelf("http://arcade:8000", accounts=lambda: {"ann@example.com": ("ann", "changed")},
                            web=self.web, clock=lambda: self.now, image=self.fetch, listing=self.list_folder)
        self.assertEqual(other.card("ann@example.com")["seed"], ann["seed"])

    def test_a_failure_is_cached_and_a_later_one_keeps_the_last_card(self):
        self.web.fail = "sign_in"
        self.assertFalse(self.shelf.card("ann@example.com")["available"])
        count = len(self.web.calls)
        self.shelf.card("ann@example.com")
        self.assertEqual(len(self.web.calls), count)
        self.web.fail = None
        self.now += 31
        self.assertTrue(self.shelf.card("ann@example.com")["available"])
        self.web.fail = "network"
        self.now += 31
        self.assertTrue(self.shelf.card("ann@example.com")["available"])

    def test_the_cover_is_only_for_the_game_on_this_persons_card(self):
        self.assertEqual(self.shelf.cover("ann@example.com", "rom1"), (b"PNG-ann", "image/png"))
        self.assertIsNone(self.shelf.cover("ann@example.com", "rom2"))
        self.assertIsNone(self.shelf.cover("bob@example.com", "rom1"))
        self.assertIsNone(self.shelf.cover("bob@example.com", "rom2"))  # no thumbnail found
        self.assertIsNone(self.shelf.cover("eve@example.com", "rom1"))
        self.assertIsNone(self.shelf.cover("ann@example.com", "../rom1"))

    def test_a_cover_uses_the_card_already_held_however_old_and_is_remembered(self):
        self.shelf.card("ann@example.com")
        self.web.calls.clear()
        self.now += 3600
        self.assertIsNotNone(self.shelf.cover("ann@example.com", "rom1"))
        self.assertIsNotNone(self.shelf.cover("ann@example.com", "rom1"))
        self.assertEqual([c[1] for c in self.web.calls], ["/api/v1/files/roms%2Fatari5200%2Fart.png"])
        self.assertEqual(self.image_calls, [])

    SNES = ("https://thumbnails.libretro.com/Nintendo%20-%20Super%20Nintendo%20Entertainment%20System"
            "/Named_Boxarts/Super%20Metroid.png")

    def test_a_game_with_no_art_of_its_own_gets_the_public_libretro_thumbnail_and_it_is_remembered(self):
        self.images[self.SNES] = (b"LIBRETRO", "image/png")
        self.assertEqual(self.shelf.cover("bob@example.com", "rom2"), (b"LIBRETRO", "image/png"))
        self.assertEqual(self.shelf.cover("bob@example.com", "rom2"), (b"LIBRETRO", "image/png"))
        self.assertEqual(self.image_calls, [self.SNES])

    def test_a_game_with_no_art_anywhere_is_not_asked_again_for_an_hour(self):
        self.assertIsNone(self.shelf.cover("bob@example.com", "rom2"))
        count = len(self.image_calls)
        self.assertGreater(count, 0)
        self.assertIsNone(self.shelf.cover("bob@example.com", "rom2"))
        self.assertEqual(len(self.image_calls), count)
        self.now += 3601
        self.assertIsNone(self.shelf.cover("bob@example.com", "rom2"))
        self.assertGreater(len(self.image_calls), count)

    def test_the_game_is_found_under_the_name_libretro_files_it_as(self):
        repo = "Nintendo_-_Super_Nintendo_Entertainment_System"
        self.listings[repo] = {"Named_Boxarts": ["Other (USA).png", "Super Metroid (Japan, USA) (En,Ja).png"]}
        raw = "https://raw.githubusercontent.com/libretro-thumbnails/" + repo + "/master/Named_Boxarts/"
        self.images[raw + "Super%20Metroid%20(Japan%2C%20USA)%20(En%2CJa).png"] = (b"NEAR", "image/png")
        self.assertEqual(self.shelf.cover("bob@example.com", "rom2"), (b"NEAR", "image/png"))
        self.shelf.cover("bob@example.com", "rom2")
        self.assertEqual(self.listing_calls.count(repo), 1)

    def test_the_next_thumbnail_is_tried_when_the_first_is_missing(self):
        self.images[self.SNES.replace("Named_Boxarts", "Named_Titles")] = (b"TITLE", "image/png")
        self.assertEqual(self.shelf.cover("bob@example.com", "rom2"), (b"TITLE", "image/png"))
        self.assertEqual(len(self.image_calls), 2)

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
        register_arcade_shelf_routes(app, {"shelf": self.shelf, "security": Security()})
        client = app.test_client()
        self.assertEqual(client.get("/api/shelves/arcade/card").get_json()["games"][0]["id"], "rom1")
        self.assertEqual(client.get("/api/shelves/arcade/cover/rom1").data, b"PNG-ann")
        self.assertEqual(client.get("/api/shelves/arcade/cover/rom2").status_code, 404)
        self.assertEqual(client.post("/api/shelves/arcade/card").status_code, 405)
        self.assertIn("kotibot_arcade_bootstrap", app.extensions)


class MapGameTests(unittest.TestCase):
    def test_unusable_records_are_dropped(self):
        self.assertEqual(map_game(None), (None, "", []))
        self.assertEqual(map_game(rom(1, "A", platform="Bad Platform")), (None, "", []))
        self.assertEqual(map_game({**rom(1, "A"), "id": "../x"}), (None, "", []))
        self.assertEqual(map_game({**rom(1, "A"), "fileName": "a/b.bin"}), (None, "", []))

    def test_a_box_art_path_that_escapes_is_ignored(self):
        game, art, urls = map_game(rom(1, "A", art="../secret.png", platform="unknownconsole"))
        self.assertEqual((game["cover"], art, urls), ("", "", []))
        self.assertEqual(map_game(rom(1, "A", art="a.png,b.png"))[1], "a.png")

    def test_the_launch_time_may_be_an_iso_string_or_milliseconds(self):
        # RetroAssembly's max(createdAt) reaches KotiBot as an ISO string; the other forms are tolerated.
        for value in ("2026-12-06T14:46:14.298Z", "2026-12-06T09:46:14.298-05:00",
                      1796568374298, "1796568374298", "2026-12-06T14:46:14"):
            self.assertEqual(map_game(rom(1, "A", played=value))[0]["playedAt"][:16], "2026-12-06T14:46", value)
        for value in (None, "", "x", True, [], {}):
            self.assertEqual(map_game(rom(1, "A", played=value))[0]["playedAt"], "", value)

    def test_the_title_falls_back_to_the_file_name_and_the_time_to_empty(self):
        game, _, _ = map_game({**rom(1, "A"), "gameName": None, "fileName": "River  Raid.a52", "lastLaunched": "x"})
        self.assertEqual(game["title"], "River Raid")
        self.assertEqual(game["playedAt"], "")
        self.assertEqual(map_game(rom(1, "A", platform="dreamcast"))[0]["platform"], "dreamcast")

    def test_the_thumbnail_addresses_are_the_ones_retroassembly_asks_for(self):
        joust = {"platform": "atari5200", "fileName": "Joust.a52"}
        self.assertEqual(thumbnail_urls(joust), [
            "https://thumbnails.libretro.com/Atari%20-%205200/" + kind + "/Joust.png"
            for kind in ("Named_Boxarts", "Named_Titles", "Named_Snaps")])
        named = {**joust, "rawGameMetadata": {"libretro": {"name": "Joust (1983) (Atari)"}}}
        urls = thumbnail_urls(named)
        self.assertEqual(urls[0], "https://thumbnails.libretro.com/Atari%20-%205200/Named_Boxarts/Joust%20(1983)%20(Atari).png")
        self.assertEqual(len(urls), 6)

    def test_thumbnail_names_are_cleaned_and_unknown_consoles_get_none(self):
        urls = thumbnail_urls({"platform": "nes", "fileName": "Q*bert: The/Game?.nes"})
        self.assertTrue(urls[0].endswith("/Named_Boxarts/Q_bert_%20The_Game_.png"), urls[0])
        self.assertEqual(thumbnail_urls({"platform": "n64", "fileName": "a.z64"}), [])
        mame = thumbnail_urls({"platform": "arcade", "fileName": "joust.zip"})
        self.assertTrue(mame[0].startswith("https://thumbnails.libretro.com/MAME/"))


class ListingTests(unittest.TestCase):
    def test_closest_name_ignores_region_tags_and_prefers_usa(self):
        names = ["Joust (Europe).png", "Joust (USA).png", "Joust 2.png"]
        self.assertEqual(closest_name("Joust.png", names), "Joust (USA).png")
        self.assertIsNone(closest_name("Pitfall.png", names))
        self.assertIsNone(closest_name("", names))

    def test_listing_reads_the_png_names_per_folder_from_githubs_file_list(self):
        import json as _json
        tree = {"tree": [{"path": "Named_Boxarts/Joust (USA).png"}, {"path": "Named_Titles/Joust (USA).png"},
                         {"path": "Named_Boxarts/sub/x.png"}, {"path": "README.md"}]}

        class Response:
            headers = {}

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def getcode(self):
                return 200

            def read(self, limit):
                return _json.dumps(tree).encode()

        class Opener:
            def open(self, *args, **kwargs):
                return Response()

        self.assertEqual(fetch_listing("Atari_-_5200", Opener()),
                         {"Named_Boxarts": ["Joust (USA).png"], "Named_Titles": ["Joust (USA).png"]})
        self.assertIsNone(fetch_listing("../evil", Opener()))


class FetchImageTests(unittest.TestCase):
    def test_only_https_on_a_listed_host_is_fetched(self):
        class Opener:
            def open(self, *args, **kwargs):
                raise AssertionError("must not be called")

        for url in ("http://thumbnails.libretro.com/a.png", "https://example.com/a.png",
                    "https://thumbnails.libretro.com.evil.test/a.png", "file:///etc/passwd"):
            self.assertIsNone(fetch_image(url, Opener()), url)

    def test_only_a_small_image_reply_is_kept(self):
        def opener(body, kind, status=200):
            class Response:
                headers = {"Content-Type": kind}

                def __enter__(self):
                    return self

                def __exit__(self, *args):
                    return False

                def getcode(self):
                    return status

                def read(self, limit):
                    return body[:limit]

            class Opener:
                def open(self, *args, **kwargs):
                    return Response()

            return Opener()

        url = "https://thumbnails.libretro.com/a.png"
        self.assertEqual(fetch_image(url, opener(b"x", "image/png; charset=x")), (b"x", "image/png"))
        self.assertIsNone(fetch_image(url, opener(b"x", "text/html")))
        self.assertIsNone(fetch_image(url, opener(b"", "image/png")))
        self.assertIsNone(fetch_image(url, opener(b"x", "image/png", 404)))
        self.assertIsNone(fetch_image(url, opener(b"x" * (module_max() + 1), "image/png")))

    def test_a_redirect_is_followed_only_to_https_on_a_listed_host(self):
        handler = _ImageRedirect()
        request = mock.Mock()
        args = (request, None, 302, "Found", {})
        self.assertIsNone(handler.redirect_request(*args, "http://thumbnails.libretro.com/b.png"))
        self.assertIsNone(handler.redirect_request(*args, "https://evil.example/b.png"))


def module_max():
    from subsystems.media.arcade_shelf import MAX_COVER_BYTES
    return MAX_COVER_BYTES


class RetroAssemblyCallTests(unittest.TestCase):
    def test_sign_in_reads_the_token_cookie_and_never_sends_the_password_in_the_url(self):
        seen = []

        class Headers:
            def get_all(self, name):
                return ["other=1; Path=/", "token=abc123; Path=/; HttpOnly"]

        class Web(RetroAssembly):
            def _send(self, path, *, headers, data=None, max_bytes=0):
                seen.append((path, data))
                return 200, Headers(), b"{}"

        self.assertEqual(Web("http://a").sign_in(("ann", "p w")), "abc123")
        self.assertEqual(seen[0][0], "/api/v1/auth/login")
        self.assertEqual(seen[0][1], b"username=ann&password=p+w")

    def test_a_sign_in_without_a_token_is_refused(self):
        class Headers:
            def get_all(self, name):
                return []

        class Web(RetroAssembly):
            def _send(self, path, *, headers, data=None, max_bytes=0):
                return 200, Headers(), b"{}"

        with self.assertRaises(Unavailable):
            Web("http://a").sign_in(("ann", "p"))

    def test_an_ended_session_is_told_apart_from_other_failures(self):
        class Web(RetroAssembly):
            status = 400

            def _send(self, path, *, headers, data=None, max_bytes=0):
                return self.status, {}, b""

        web = Web("http://a")
        with self.assertRaises(Unavailable) as caught:
            web.get("t", "/x")
        self.assertEqual(caught.exception.reason, "session")
        web.status = 500
        with self.assertRaises(Unavailable) as caught:
            web.get("t", "/x")
        self.assertEqual(caught.exception.reason, "http_500")


class SetArcadeAccountTests(unittest.TestCase):
    def test_merge_adds_replaces_and_removes_one_person(self):
        text = setter.merge('', 'a@example.test', 'ann', 'one')
        text = setter.merge(text, 'b@example.test', 'bo', 'two')
        text = setter.merge(text, 'a@example.test', 'ann', 'three')
        self.assertEqual(json.loads(text)['a@example.test']['password'], 'three')
        text = setter.merge(text, 'a@example.test', '', '')
        self.assertEqual(list(json.loads(text)), ['b@example.test'])

    def test_kotibot_reads_what_the_script_writes(self):
        text = setter.merge('', 'a@example.test', 'ann', 'one two')
        with tempfile.TemporaryDirectory() as folder:
            setter.write(os.path.join(folder, ACCOUNTS_CREDENTIAL), text, owner=None)
            with mock.patch.dict(os.environ, {'KOTIBOT_CREDENTIALS_DIR': folder, 'CREDENTIALS_DIRECTORY': ''}):
                accounts = parse_accounts(read_text_credential(ACCOUNTS_CREDENTIAL))
            if os.name == 'posix':
                self.assertEqual(os.stat(os.path.join(folder, ACCOUNTS_CREDENTIAL)).st_mode & 0o777, 0o600)
        self.assertEqual(accounts['a@example.test'], ('ann', 'one two'))

    def test_the_script_and_kotibot_agree_on_the_credential_name_and_address(self):
        self.assertEqual(Path(setter.PATH).name, ACCOUNTS_CREDENTIAL)
        self.assertEqual(setter.ARCADE, "http://172.18.0.1:8001")


def page_data(roms, route="routes/library-roms"):
    """The reply of RetroAssembly's game list page, flattened the way React Router writes it."""
    values = []

    def put(value):
        if value is None:
            return -5
        at = len(values)
        values.append(None)
        if isinstance(value, dict):
            values[at] = {f"_{put(k)}": put(v) for k, v in value.items()}
        elif isinstance(value, list):
            values[at] = [put(v) for v in value]
        else:
            values[at] = value
        return at

    put({"root": {"data": {}}, route: {"data": {"roms": roms, "pagination": {"total": len(roms)}}}})

    return (json.dumps(values) + "\n").encode()


class FavoriteTests(unittest.TestCase):
    def test_favorites_are_read_only_when_asked_for_and_their_art_may_be_fetched(self):
        web = FakeWeb()
        shelf = ArcadeShelf("http://arcade:8000", accounts=lambda: ACCOUNTS, web=web, clock=lambda: 1000.0)
        email = next(iter(ACCOUNTS))
        self.assertNotIn("more", shelf.card(email))
        self.assertFalse([call for call in web.calls if "favorites" in str(call)])
        more = shelf.card(email, ("fav",))["more"]
        self.assertEqual([game["title"] for game in more["fav"]], ["Pitfall"])
        self.assertIsNotNone(shelf.cover(email, "rom9"))


class AddedAndSearchTests(unittest.TestCase):
    def setUp(self):
        self.web = FakeWeb()
        self.shelf = ArcadeShelf("http://arcade:8000", accounts=lambda: ACCOUNTS, web=self.web,
                                 clock=lambda: 1000.0, image=lambda url: None, listing=lambda url: None)
        self.web.newest = [rom(7, "Joust"), rom(8, "Tempest", art=None)]

    def test_the_game_list_data_is_decoded(self):
        roms = page_data_roms(page_data([{"id": "a", "gameName": None}]))
        self.assertEqual(roms, [{"id": "a", "gameName": None}])
        values = [["D", 5]]
        self.assertIsNone(page_data_roms(json.dumps(values).encode()))

        for body in (b"", b"<html>", b"{}", page_data([], route="routes/login")):
            self.assertIsNone(page_data_roms(body))

    def test_the_card_carries_the_newest_games_and_serves_their_art(self):
        card = self.shelf.card("ann@example.com")
        self.assertEqual([g["title"] for g in card["added"]], ["Joust", "Tempest"])
        self.assertIn(("get", ADDED_PATH, "ann"), self.web.calls)
        self.assertEqual(self.shelf.cover("ann@example.com", "rom7")[0], b"PNG-ann")
        self.assertIsNone(self.shelf.cover("ann@example.com", "rom99"))

    def test_an_unreadable_game_list_leaves_the_rest_of_the_card(self):
        self.web.newest = None
        card = self.shelf.card("ann@example.com")
        self.assertEqual((card["available"], card["added"], len(card["games"])), (True, [], 1))

    def test_search_returns_games_and_allows_only_their_covers(self):
        self.web.found = [rom(9, "Qix")]
        self.assertIsNone(self.shelf.cover("ann@example.com", "rom9"))
        reply = self.shelf.search("ann@example.com", "  qix  game ")
        self.assertEqual([g["title"] for g in reply["items"]], ["Qix"])
        self.assertIn(("get", "/api/v1/roms/search?query=qix+game&page_size=24", "ann"), self.web.calls)
        self.assertEqual(self.shelf.cover("ann@example.com", "rom9")[0], b"PNG-ann")
        self.assertIsNone(self.shelf.cover("bob@example.com", "rom9"))
        self.assertEqual(self.shelf.search("nobody@example.com", "qix"), {"ok": True, "available": False})
        self.assertEqual(self.shelf.search("ann@example.com", "   ")["items"], [])


if __name__ == "__main__":
    unittest.main()


class ArcadeWatermarkIconTests(unittest.TestCase):
    def test_every_watermark_icon_is_a_registered_font_awesome_free_file(self):
        from pathlib import Path
        root = Path(__file__).resolve().parents[3]
        css = (root / "static/css/kotibot-icons.css").read_text(encoding="utf-8")
        script = (root / "static/js/dashboard-arcade-shelf.js").read_text(encoding="utf-8")
        for name in ("gamepad", "coins", "dice", "puzzle-piece", "trophy", "ghost", "robot", "hat-wizard"):
            svg = root / f"static/img/dashboard-icons/fas__{name}.svg"
            self.assertIn("Font Awesome Free Solid", svg.read_text(encoding="utf-8"), name)
            self.assertIn(f'.koti-fa-{name} {{ --koti-icon-url: url("../img/dashboard-icons/fas__{name}.svg"); }}', css)
            self.assertIn(f'"{name}"', script)


class ArcadeTitleIconTests(unittest.TestCase):
    def test_the_card_title_stands_alone_and_the_footer_icon_is_registered(self):
        from pathlib import Path
        root = Path(__file__).resolve().parents[3]
        css = (root / "static/css/kotibot-icons.css").read_text(encoding="utf-8")
        script = (root / "static/js/dashboard-arcade-shelf.js").read_text(encoding="utf-8")
        self.assertIn("dashboardCardHeader({ title, linked: true })", script)
        self.assertIn('.koti-icon-joystick { --koti-icon-url: url("../img/dashboard-icons/koti__joystick.svg"); }', css)
        self.assertTrue((root / "static/img/dashboard-icons/koti__joystick.svg").is_file())
        render = (root / "static/js/dashboard-render.js").read_text(encoding="utf-8")
        self.assertIn('{ label: "Arcade", icon: "koti-icon-joystick",', render)


class JukeboxIconTests(unittest.TestCase):
    def setUp(self):
        from pathlib import Path
        self.root = Path(__file__).resolve().parents[3]
        self.read = lambda path: (self.root / path).read_text(encoding="utf-8")
        self.render = self.read("static/js/dashboard-render.js")

    def test_the_jukebox_footer_uses_the_music_notes(self):
        self.assertIn('dashboardCardHeader({ title: "Jukebox", linked: true })',
                      self.read("static/js/dashboard-jukebox-shelf.js"))
        self.assertIn('{ label: "Jukebox", icon: "koti-fa-itunes-note",', self.render)
        self.assertIn('.koti-fa-itunes-note { --koti-icon-url: url("../img/dashboard-icons/fab__itunes-note.svg"); }',
                      self.read("static/css/kotibot-icons.css"))
        self.assertTrue((self.root / "static/img/dashboard-icons/fab__itunes-note.svg").is_file())


class LibraryIconTests(unittest.TestCase):
    def setUp(self):
        from pathlib import Path
        self.root = Path(__file__).resolve().parents[3]
        self.read = lambda path: (self.root / path).read_text(encoding="utf-8")
        self.render = self.read("static/js/dashboard-render.js")

    def test_the_card_title_stands_alone_and_the_footer_is_a_closed_book(self):
        script = self.read("static/js/dashboard-library-shelf.js")
        self.assertIn('dashboardCardHeader({ title: "Library", linked: true })', script)
        self.assertNotIn("watermark", script)
        self.assertIn('control("a", "book-open", "Read", "is-primary")', script)
        self.assertIn('{ label: "Library", icon: "koti-fa-book",', self.render)
