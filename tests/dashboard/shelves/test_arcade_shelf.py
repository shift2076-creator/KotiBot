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
    ACCOUNTS_CREDENTIAL, ArcadeShelf, RetroAssembly, Unavailable, map_game, register_arcade_shelf_routes)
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

        if path.startswith("/api/v1/files/"):
            return "image/png", f"PNG-{user}".encode()

        raise Unavailable("http_404")


class ArcadeShelfTests(unittest.TestCase):
    def setUp(self):
        self.now = 1000.0
        self.web = FakeWeb()
        self.shelf = ArcadeShelf("http://arcade:8000", accounts=lambda: ACCOUNTS,
                                 web=self.web, clock=lambda: self.now)

    def test_each_person_sees_only_their_own_last_game(self):
        ann = self.shelf.card("Ann@Example.com")
        bob = self.shelf.card("bob@example.com")
        self.assertEqual(ann["game"], {
            "id": "rom1", "title": "Missile Command", "platform": "Atari 5200",
            "playedAt": "2026-12-06T12:00:00Z", "cover": "/api/shelves/arcade/cover/rom1",
            "path": "/library/platform/atari5200/rom/Missile%20Command.bin"})
        self.assertEqual(bob["game"]["title"], "Super Metroid")
        self.assertEqual(bob["game"]["platform"], "SNES")
        self.assertEqual(bob["game"]["cover"], "")
        self.assertNotIn("pw-a", json.dumps(ann))
        self.assertNotIn("roms/atari5200", json.dumps(ann))

    def test_no_sign_in_means_no_card_and_no_calls(self):
        self.assertEqual(self.shelf.card("eve@example.com"), {"ok": True, "available": False})
        self.assertEqual(self.shelf.card(""), {"ok": True, "available": False})
        self.assertEqual(self.web.calls, [])

    def test_a_person_with_no_history_gets_a_card_with_no_game(self):
        self.web.history["ann"] = []
        self.assertEqual(self.shelf.card("ann@example.com"), {"ok": True, "available": True, "game": None})

    def test_one_sign_in_serves_later_reads_and_an_ended_session_signs_in_again(self):
        self.shelf.card("ann@example.com")
        self.now += 31
        self.shelf.card("ann@example.com")
        self.assertEqual([c for c in self.web.calls if c[0] == "sign_in"], [("sign_in", "ann")])
        self.web.valid["ann"] = "something-else"
        self.now += 31
        self.assertTrue(self.shelf.card("ann@example.com")["available"])
        self.assertEqual(len([c for c in self.web.calls if c[0] == "sign_in"]), 2)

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
        self.assertIsNone(self.shelf.cover("bob@example.com", "rom2"))
        self.assertIsNone(self.shelf.cover("eve@example.com", "rom1"))
        self.assertIsNone(self.shelf.cover("ann@example.com", "../rom1"))

    def test_a_cover_uses_the_card_already_held_however_old_and_is_remembered(self):
        self.shelf.card("ann@example.com")
        self.web.calls.clear()
        self.now += 3600
        self.assertIsNotNone(self.shelf.cover("ann@example.com", "rom1"))
        self.assertIsNotNone(self.shelf.cover("ann@example.com", "rom1"))
        self.assertEqual([c[1] for c in self.web.calls], ["/api/v1/files/roms%2Fatari5200%2Fart.png"])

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
        self.assertEqual(client.get("/api/shelves/arcade/card").get_json()["game"]["id"], "rom1")
        self.assertEqual(client.get("/api/shelves/arcade/cover/rom1").data, b"PNG-ann")
        self.assertEqual(client.get("/api/shelves/arcade/cover/rom2").status_code, 404)
        self.assertEqual(client.post("/api/shelves/arcade/card").status_code, 405)
        self.assertIn("kotibot_arcade_bootstrap", app.extensions)


class MapGameTests(unittest.TestCase):
    def test_unusable_records_are_dropped(self):
        self.assertEqual(map_game(None), (None, ""))
        self.assertEqual(map_game(rom(1, "A", platform="Bad Platform")), (None, ""))
        self.assertEqual(map_game({**rom(1, "A"), "id": "../x"}), (None, ""))
        self.assertEqual(map_game({**rom(1, "A"), "fileName": "a/b.bin"}), (None, ""))

    def test_a_box_art_path_that_escapes_is_ignored(self):
        game, art = map_game(rom(1, "A", art="../secret.png"))
        self.assertEqual((game["cover"], art), ("", ""))
        self.assertEqual(map_game(rom(1, "A", art="a.png,b.png"))[1], "a.png")

    def test_the_launch_time_may_be_an_iso_string_or_milliseconds(self):
        # RetroAssembly's max(createdAt) reaches KotiBot as an ISO string; the other forms are tolerated.
        for value in ("2026-12-06T14:46:14.298Z", "2026-12-06T09:46:14.298-05:00",
                      1796568374298, "1796568374298", "2026-12-06T14:46:14"):
            self.assertEqual(map_game(rom(1, "A", played=value))[0]["playedAt"][:16], "2026-12-06T14:46", value)
        for value in (None, "", "x", True, [], {}):
            self.assertEqual(map_game(rom(1, "A", played=value))[0]["playedAt"], "", value)

    def test_the_title_falls_back_to_the_file_name_and_the_time_to_empty(self):
        game, _ = map_game({**rom(1, "A"), "gameName": None, "fileName": "River  Raid.a52", "lastLaunched": "x"})
        self.assertEqual(game["title"], "River Raid")
        self.assertEqual(game["playedAt"], "")
        self.assertEqual(map_game(rom(1, "A", platform="dreamcast"))[0]["platform"], "dreamcast")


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


if __name__ == "__main__":
    unittest.main()
