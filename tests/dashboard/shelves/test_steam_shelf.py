import json
import os
import tempfile
import unittest
from urllib import parse as urlparse

from flask import Flask

from server_core import app_sign_ins
from subsystems.media.calibre_shelf import Unavailable
from subsystems.media.steam_shelf import (
    COVER_ROUTE, KEY_CREDENTIAL, LINKS_CREDENTIAL, OPENID_NS, OPENID_URL, PENDING_SECONDS, STATE_COOKIE,
    SteamLinker, SteamShelf, fetch_image, link_for, register_steam_routes, shared_key)
from subsystems.security.security_routes import request_policy

KEY = "0123456789ABCDEF0123456789ABCDEF"
ANN, BOB = "ann@example.com", "bob@example.com"
ANN_ID, BOB_ID = "76561190000000001", "76561190000000002"


class FakeWeb:
    def __init__(self):
        self.calls = []
        self.fail = None
        self.profiles = {ANN_ID: {"personaname": "Ann", "communityvisibilitystate": 3},
                         BOB_ID: {"personaname": "Bob", "communityvisibilitystate": 1}}
        self.played = {ANN_ID: ([{"appid": 489830, "name": "Skyrim", "playtime_2weeks": 720},
                                 {"appid": 275850, "name": "No Man's Sky", "playtime_2weeks": 240},
                                 {"appid": 1086940, "name": "Baldur's Gate 3", "playtime_2weeks": 60}], True),
                       BOB_ID: ([], False)}

    def summary(self, key, steamid):
        self.calls.append(("summary", steamid))

        if self.fail:
            raise Unavailable(self.fail)

        return dict(self.profiles.get(steamid, {}))

    def recent(self, key, steamid):
        self.calls.append(("recent", steamid))

        if self.fail:
            raise Unavailable(self.fail)

        return self.played.get(steamid, ([], False))


    def owned(self, key, steamid):
        self.calls.append(("owned", steamid))

        return [{"appid": 620, "name": "Portal 2", "playtime_forever": 90},
                {"appid": 70, "name": "Half-Life", "playtime_forever": 600},
                {"appid": 10, "name": "Never opened", "playtime_forever": 0}] if steamid == ANN_ID else []


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class StoreCase(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        app_sign_ins.configure(os.path.join(self.folder.name, "sign-ins.json"), lambda credential: [])
        self.addCleanup(app_sign_ins.configure, None)
        app_sign_ins.store_shared(KEY_CREDENTIAL, {"key": KEY})
        app_sign_ins.store(LINKS_CREDENTIAL, ANN, {"steamid": ANN_ID, "name": "Ann"})
        app_sign_ins.store(LINKS_CREDENTIAL, BOB, {"steamid": BOB_ID, "name": "Bob"})


class MostPlayedTests(StoreCase):
    def test_most_played_is_by_all_time_and_shows_without_recent_play(self):
        web, images = FakeWeb(), []
        web.played[ANN_ID] = ([], True)
        shelf = SteamShelf(web=web, image=lambda url: images.append(url) or (b"x", "image/jpeg"), clock=Clock())
        self.assertFalse(shelf.card(ANN)["available"])
        self.assertNotIn(("owned", ANN_ID), web.calls)
        card = shelf.card(ANN, ("most",))
        self.assertTrue(card["available"])
        self.assertEqual([(g["title"], g["minutes"], g["total"]) for g in card["more"]["most"]],
                         [("Half-Life", 600, True), ("Portal 2", 90, True)])
        self.assertIsNotNone(shelf.cover(ANN, "70"))
        self.assertIsNone(shelf.cover(BOB, "70"))


class CardTests(StoreCase):
    def setUp(self):
        super().setUp()
        self.web, self.clock, self.images = FakeWeb(), Clock(), []

        def image(url):
            self.images.append(url)

            if "1086940" in url:
                return None

            return (b"JPEG", "image/jpeg") if "library_600x900" in url and "275850" not in url else \
                ((b"HEAD", "image/jpeg") if "275850" in url and "header" in url else None)

        self.shelf = SteamShelf(web=self.web, image=image, clock=self.clock)

    def test_recent_games_come_in_order_with_cover_routes(self):
        card = self.shelf.card(ANN)
        self.assertTrue(card["available"])
        self.assertEqual([g["title"] for g in card["games"]], ["Skyrim", "No Man's Sky", "Baldur's Gate 3"])
        self.assertEqual(card["games"][0]["cover"], COVER_ROUTE + "489830")
        self.assertEqual(card["games"][0]["minutes"], 720)
        self.assertNotIn("profile_public", card)

    def test_a_game_in_progress_is_not_announced_or_looked_up(self):
        self.web.profiles[ANN_ID].update(gameid="1086940", gameextrainfo="Baldur's Gate 3")
        card = self.shelf.card(ANN)
        self.assertNotIn("playing", card)
        self.assertEqual(card["games"][0]["title"], "Skyrim")
        self.assertEqual(self.web.calls, [("recent", ANN_ID)])

    def test_no_link_or_no_key_means_no_card(self):
        self.assertEqual(self.shelf.card("eve@example.com"), {"ok": True, "available": False})
        app_sign_ins.store_shared(KEY_CREDENTIAL, None)
        self.assertEqual(self.shelf.card(ANN), {"ok": True, "available": False})
        self.assertEqual(self.web.calls, [])

    def test_a_person_whose_games_are_hidden_gets_no_card(self):
        self.assertFalse(self.shelf.card(BOB)["available"])

    def test_steam_is_asked_once_in_the_cache_window_and_again_after(self):
        self.shelf.card(ANN)
        self.shelf.card(ANN)
        self.assertEqual(len(self.web.calls), 1)
        self.clock.now += 21
        self.shelf.card(ANN)
        self.assertEqual(len(self.web.calls), 2)

    def test_a_failure_keeps_the_last_card_and_a_first_failure_hides_it(self):
        self.web.fail = "network"
        self.assertEqual(self.shelf.card(ANN), {"ok": True, "available": False, "reason": "unavailable"})
        self.web.fail = None
        self.clock.now += 21
        self.assertTrue(self.shelf.card(ANN)["available"])
        self.web.fail = "network"
        self.clock.now += 21
        self.assertTrue(self.shelf.card(ANN)["available"])

    def test_malformed_game_rows_are_dropped(self):
        self.web.played[ANN_ID] = ([{"appid": "../x", "name": "Bad"}, {"appid": 5, "name": ""}, {"appid": 7, "name": "Ok\x00 Game"}], True)
        self.assertEqual([g["title"] for g in self.shelf.card(ANN)["games"]], ["Ok Game"])

    def test_check_reports_what_steam_shows_without_caching(self):
        seen = self.shelf.check(ANN)
        self.assertTrue(seen["profile_public"] and seen["games_visible"])
        seen = self.shelf.check(BOB)
        self.assertFalse(seen["profile_public"] or seen["games_visible"])
        self.assertIsNone(self.shelf.check("eve@example.com"))

    def test_covers_only_for_games_the_card_shows(self):
        self.assertIsNone(self.shelf.cover(ANN, "489830"))
        self.shelf.card(ANN)
        self.assertEqual(self.shelf.cover(ANN, "489830"), (b"JPEG", "image/jpeg"))
        self.assertIsNone(self.shelf.cover(BOB, "489830"))
        self.assertIsNone(self.shelf.cover(ANN, "999"))
        self.assertIsNone(self.shelf.cover(ANN, "../etc"))

    def test_a_cover_falls_back_to_the_header_and_a_miss_is_not_asked_again(self):
        self.shelf.card(ANN)
        self.assertEqual(self.shelf.cover(ANN, "275850"), (b"HEAD", "image/jpeg"))
        self.assertTrue(self.images[-1].endswith("/275850/header.jpg"))
        self.assertIsNone(self.shelf.cover(ANN, "1086940"))
        self.images.clear()
        self.assertIsNone(self.shelf.cover(ANN, "1086940"))
        self.assertEqual(self.images, [])
        self.assertEqual(self.shelf.cover(ANN, "489830"), (b"JPEG", "image/jpeg"))
        self.images.clear()
        self.assertEqual(self.shelf.cover(ANN, "489830"), (b"JPEG", "image/jpeg"))
        self.assertEqual(self.images, [])

    def test_images_come_only_from_listed_https_hosts(self):
        for url in ("http://cdn.cloudflare.steamstatic.com/a.jpg", "https://example.com/a.jpg",
                    "https://cdn.cloudflare.steamstatic.com.evil.test/a.jpg"):
            self.assertIsNone(fetch_image(url, opener=object()), url)


class LinkerTests(unittest.TestCase):
    def setUp(self):
        self.clock, self.asked = Clock(), []
        self.valid = True
        self.linker = SteamLinker(verify=self.verify, clock=self.clock)

    def verify(self, fields):
        self.asked.append(fields)
        return self.valid

    def start(self):
        address, state = self.linker.begin(ANN, "https://kotibot.lan")
        query = dict(urlparse.parse_qsl(urlparse.urlsplit(address).query))
        return address, state, query

    def answer(self, state, query, **changes):
        fields = {"state": state, "openid.ns": OPENID_NS, "openid.mode": "id_res", "openid.op_endpoint": OPENID_URL,
                  "openid.claimed_id": "https://steamcommunity.com/openid/id/" + ANN_ID,
                  "openid.identity": "https://steamcommunity.com/openid/id/" + ANN_ID,
                  "openid.return_to": query["openid.return_to"], "openid.response_nonce": "n", "openid.assoc_handle": "h",
                  "openid.signed": "signed,op_endpoint,claimed_id,identity,return_to,response_nonce,assoc_handle",
                  "openid.sig": "s"}
        fields.update(changes)
        return {name: value for name, value in fields.items() if value is not None}

    def test_the_request_goes_to_steam_and_names_this_page(self):
        address, state, query = self.start()
        self.assertTrue(address.startswith(OPENID_URL + "?"))
        self.assertEqual(query["openid.realm"], "https://kotibot.lan")
        self.assertEqual(query["openid.return_to"], "https://kotibot.lan/api/steam/return?state=" + state)
        self.assertEqual(query["openid.mode"], "checkid_setup")

    def test_a_confirmed_answer_gives_the_steam_id_for_the_person_who_started_it(self):
        _, state, query = self.start()
        self.assertEqual(self.linker.finish(self.answer(state, query), state), (ANN, ANN_ID, "https://kotibot.lan"))
        self.assertEqual(self.asked[0]["openid.sig"], "s")

    def test_an_answer_works_once(self):
        _, state, query = self.start()
        self.assertIsNotNone(self.linker.finish(self.answer(state, query), state))
        self.assertIsNone(self.linker.finish(self.answer(state, query), state))

    def test_the_browser_that_started_it_must_bring_it_back(self):
        _, state, query = self.start()
        self.assertIsNone(self.linker.finish(self.answer(state, query), ""))
        _, state, query = self.start()
        self.assertIsNone(self.linker.finish(self.answer(state, query), "other"))
        self.assertEqual(self.asked, [])

    def test_an_unknown_or_old_state_is_refused(self):
        _, state, query = self.start()
        self.assertIsNone(self.linker.finish(self.answer("nope", query), "nope"))
        self.clock.now += PENDING_SECONDS + 1
        self.assertIsNone(self.linker.finish(self.answer(state, query), state))

    def test_anything_not_exactly_what_was_asked_is_refused(self):
        for change in ({"openid.return_to": "https://evil.test/api/steam/return"},
                       {"openid.op_endpoint": "https://evil.test/openid/login"},
                       {"openid.mode": "cancel"},
                       {"openid.claimed_id": "https://evil.test/openid/id/" + ANN_ID},
                       {"openid.claimed_id": "https://steamcommunity.com/openid/id/12345"},
                       {"openid.identity": "https://steamcommunity.com/openid/id/" + BOB_ID},
                       {"openid.signed": "signed,op_endpoint"},
                       {"openid.ns": None}):
            _, state, query = self.start()
            self.assertIsNone(self.linker.finish(self.answer(state, query, **change), state), change)
        self.assertEqual(self.asked, [])

    def test_steams_own_check_decides(self):
        _, state, query = self.start()
        self.valid = False
        self.assertIsNone(self.linker.finish(self.answer(state, query), state))

        def down(fields):
            raise Unavailable("network")

        linker = SteamLinker(verify=down, clock=self.clock)
        _, state = linker.begin(ANN, "https://kotibot.lan")
        self.assertIsNone(linker.finish(self.answer(state, {"openid.return_to": "https://kotibot.lan/api/steam/return?state=" + state}), state))

    def test_waiting_sign_ins_are_bounded(self):
        for _ in range(200):
            self.linker.begin(ANN, "https://kotibot.lan")
        self.assertLessEqual(len(self.linker._pending), 64)


class RouteTests(StoreCase):
    def setUp(self):
        super().setUp()
        self.web = FakeWeb()
        self.who, self.role, self.audits, self.limit = ANN, "user", [], False
        outer = self

        class Security:
            def dashboard_session_email(self):
                return outer.who

            def dashboard_session_role(self):
                return outer.role

            def dashboard_users(self):
                return {ANN: {}, BOB: {}}

            def audit(self, event, status=0, **fields):
                outer.audits.append((event, fields.get("email")))

            def _rate_limit(self, *args):
                return outer.limit

        self.verified = True
        self.shelf = SteamShelf(web=self.web, image=lambda url: None)
        self.linker = SteamLinker(verify=lambda fields: self.verified)
        self.app = Flask(__name__)
        register_steam_routes(self.app, {"security": Security(), "shelf": self.shelf, "linker": self.linker})
        self.client = self.app.test_client()

    def link_through_steam(self, **changes):
        started = self.client.post("/api/steam/start", json={"origin": "http://localhost"}, base_url="http://localhost")
        address = started.get_json()["url"]
        query = dict(urlparse.parse_qsl(urlparse.urlsplit(address).query))
        state = urlparse.parse_qs(urlparse.urlsplit(query["openid.return_to"]).query)["state"][0]
        fields = {"state": state, "openid.ns": OPENID_NS, "openid.mode": "id_res", "openid.op_endpoint": OPENID_URL,
                  "openid.claimed_id": "https://steamcommunity.com/openid/id/" + BOB_ID,
                  "openid.identity": "https://steamcommunity.com/openid/id/" + BOB_ID,
                  "openid.return_to": query["openid.return_to"], "openid.response_nonce": "n",
                  "openid.assoc_handle": "h", "openid.sig": "s",
                  "openid.signed": "signed,op_endpoint,claimed_id,identity,return_to,response_nonce,assoc_handle"}
        fields.update(changes)
        return started, self.client.get("/api/steam/return?" + urlparse.urlencode(fields))

    def test_every_route_needs_a_person_except_steams_return(self):
        self.who = ""
        for method, path in (("get", "/api/steam"), ("post", "/api/steam/start"), ("post", "/api/steam/unlink"),
                             ("post", "/api/steam/key")):
            self.assertEqual(getattr(self.client, method)(path, json={}).status_code, 403, path)
        self.assertEqual(request_policy("GET", "/api/steam/return"), "public")
        self.assertEqual(request_policy("GET", "/api/steam"), "dashboard")
        self.assertEqual(request_policy("POST", "/api/steam/start"), "dashboard")

    def test_status_says_what_the_person_needs_to_do(self):
        app_sign_ins.store(LINKS_CREDENTIAL, ANN, None)
        reply = self.client.get("/api/steam").get_json()
        self.assertEqual((reply["ready"], reply["linked"], "key_saved" in reply), (True, False, False))
        self.role = "admin"
        self.assertTrue(self.client.get("/api/steam").get_json()["key_saved"])
        app_sign_ins.store_shared(KEY_CREDENTIAL, None)
        self.assertFalse(self.client.get("/api/steam").get_json()["ready"])

    def test_status_shows_what_steam_shows(self):
        self.web.profiles[ANN_ID].update(gameid="489830", gameextrainfo="Skyrim")
        reply = self.client.get("/api/steam").get_json()
        self.assertEqual((reply["linked"], reply["name"], reply["profile_public"], reply["games_visible"]),
                         (True, "Ann", True, True))
        self.assertNotIn("playing", reply)
        self.web.fail = "network"
        self.assertNotIn("profile_public", self.client.get("/api/steam").get_json())

    def test_only_an_admin_saves_the_key_and_steam_must_accept_it(self):
        self.assertEqual(self.client.post("/api/steam/key", json={"key": KEY}).status_code, 403)
        self.role = "admin"
        self.assertEqual(self.client.post("/api/steam/key", json={"key": "short"}).get_json()["error"], "key_incomplete")
        self.web.fail = "key"
        self.assertEqual(self.client.post("/api/steam/key", json={"key": "A" * 32}).get_json()["error"], "key_refused")
        self.web.fail = "network"
        self.assertEqual(self.client.post("/api/steam/key", json={"key": "A" * 32}).status_code, 502)
        self.assertEqual(shared_key(), KEY)
        self.web.fail = None
        self.assertEqual(self.client.post("/api/steam/key", json={"key": "A" * 32}).status_code, 200)
        self.assertEqual(shared_key(), "A" * 32)
        self.assertEqual(self.client.post("/api/steam/key", json={"remove": True}).get_json()["ready"], False)
        self.assertEqual(shared_key(), "")
        self.assertIn(("steam_key_saved", ANN), self.audits)

    def test_the_key_is_never_in_a_reply(self):
        self.role = "admin"
        for reply in (self.client.get("/api/steam"), self.client.post("/api/steam/key", json={"key": KEY})):
            self.assertNotIn(KEY.encode(), reply.data)

    def test_starting_needs_a_saved_key_and_this_pages_own_address(self):
        post = lambda origin: self.client.post("/api/steam/start", json={"origin": origin}, base_url="http://localhost")
        self.assertEqual(post("http://evil.test").get_json()["error"], "bad_origin")
        self.assertEqual(post("http://localhost/path").get_json()["error"], "bad_origin")
        self.assertEqual(post("javascript:alert(1)").get_json()["error"], "bad_origin")
        reply = post("http://localhost")
        self.assertEqual(reply.status_code, 200)
        self.assertIn("steamcommunity.com/openid/login", reply.get_json()["url"])
        cookie = reply.headers["Set-Cookie"]
        self.assertIn(STATE_COOKIE, cookie)
        self.assertIn("HttpOnly", cookie)
        self.assertIn("SameSite=Lax", cookie)
        app_sign_ins.store_shared(KEY_CREDENTIAL, None)
        self.assertEqual(post("http://localhost").get_json()["error"], "not_set_up")

    def test_a_confirmed_sign_in_links_the_person_who_started_it(self):
        self.who = BOB
        self.web.profiles[BOB_ID]["personaname"] = "Bobby"
        app_sign_ins.store(LINKS_CREDENTIAL, BOB, None)
        _, reply = self.link_through_steam()
        self.assertIn(b"steam=linked", reply.data)
        self.assertEqual(link_for(BOB), {"steamid": BOB_ID, "name": "Bobby"})
        self.assertIn(("steam_linked", BOB), self.audits)
        # The SteamID is never put in an address or page.
        self.assertNotIn(BOB_ID.encode(), reply.data)

    def test_the_answer_needs_no_session_because_the_cookie_does_not_come_back(self):
        self.who = BOB
        app_sign_ins.store(LINKS_CREDENTIAL, BOB, None)
        started = self.client.post("/api/steam/start", json={"origin": "http://localhost"}, base_url="http://localhost")
        self.who = ""
        query = dict(urlparse.parse_qsl(urlparse.urlsplit(started.get_json()["url"]).query))
        state = urlparse.parse_qs(urlparse.urlsplit(query["openid.return_to"]).query)["state"][0]
        answer = {"state": state, "openid.ns": OPENID_NS, "openid.mode": "id_res", "openid.op_endpoint": OPENID_URL,
                  "openid.claimed_id": "https://steamcommunity.com/openid/id/" + BOB_ID,
                  "openid.identity": "https://steamcommunity.com/openid/id/" + BOB_ID,
                  "openid.return_to": query["openid.return_to"], "openid.response_nonce": "n",
                  "openid.assoc_handle": "h", "openid.sig": "s",
                  "openid.signed": "signed,op_endpoint,claimed_id,identity,return_to,response_nonce,assoc_handle"}
        self.assertIn(b"steam=linked", self.client.get("/api/steam/return?" + urlparse.urlencode(answer)).data)
        self.assertEqual(link_for(BOB)["steamid"], BOB_ID)

    def test_an_answer_without_the_start_cookie_or_steams_yes_links_nothing(self):
        self.who = BOB
        app_sign_ins.store(LINKS_CREDENTIAL, BOB, None)
        self.verified = False
        _, reply = self.link_through_steam()
        self.assertIn(b"steam=failed", reply.data)
        self.assertIsNone(link_for(BOB))
        self.client.delete_cookie(STATE_COOKIE, path="/api/steam")
        self.verified = True
        _, reply = self.link_through_steam()
        self.assertIsNotNone(link_for(BOB))
        stray = self.app.test_client().get("/api/steam/return?state=x")
        self.assertIn(b"steam=failed", stray.data)

    def test_unlink_removes_only_this_persons_link(self):
        self.assertFalse(self.client.post("/api/steam/unlink").get_json()["linked"])
        self.assertIsNone(link_for(ANN))
        self.assertIsNotNone(link_for(BOB))

    def test_card_and_cover_routes_act_for_the_signed_in_person(self):
        card = self.client.get("/api/shelves/steam/card").get_json()
        self.assertEqual(card["games"][0]["title"], "Skyrim")
        self.assertEqual(self.client.get(card["games"][0]["cover"]).status_code, 404)
        self.who = ""
        self.assertFalse(self.client.get("/api/shelves/steam/card").get_json()["available"])
        self.assertEqual(self.client.post("/api/shelves/steam/card").status_code, 405)


if __name__ == "__main__":
    unittest.main()
