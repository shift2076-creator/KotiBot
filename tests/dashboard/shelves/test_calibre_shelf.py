import importlib.util
import json
import os
import tempfile
import threading
import unittest
from pathlib import Path

from flask import Flask

from subsystems.media import calibre_shelf as module
from subsystems.media.calibre_shelf import (
    CalibreShelf, Unavailable, parse_accounts, register_calibre_shelf_routes)

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location(
    "set_calibre_account", ROOT / "deploy/stack/kotibot/set_calibre_account.py")
setter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(setter)

ACCOUNTS = {"ann@example.com": ("ann", "pw-a"), "bob@example.com": ("bob", "pw-b")}


def feed(*entries):
    return ('<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom">'
            + "".join(entries) + "</feed>").encode()


def book(number, title, formats=("EPUB",), author="A| B"):
    links = f'<link href="/opds/cover/{number}" rel="http://opds-spec.org/image"/>'
    links += "".join(f'<link href="/opds/download/{number}/{f.lower()}/" title="{f}"/>' for f in formats)
    return f"<entry><title>{title}</title><author><name>{author}</name></author>{links}</entry>"


def shelf_entry(number, name):
    return f'<entry><title>{name}</title><link href="/opds/shelf/{number}"/></entry>'


class FakeWeb:
    def __init__(self):
        self.reading = {"ann": [(1, "Dracula")], "bob": [(2, "Emma")]}
        self.read = set()
        self.posts = []
        self.calls = []
        self.fail = None
        self.remove_status = 204
        self.add_status = 204
        self.has_shelf = True
        self.created = None

    def get(self, account, path, max_bytes=0):
        user = account[0]
        self.calls.append((user, path))
        if self.fail:
            raise Unavailable(self.fail)
        if path == "/opds/shelfindex":
            own = [shelf_entry(5, "Reading")] if self.has_shelf else []
            return "x", feed(shelf_entry(9, "Reading (Public)"), *own)
        if path == "/opds/shelf/5":
            return "x", feed(*[book(n, t) for n, t in self.reading[user]])
        if path == "/opds/new":
            return "x", feed(book(7, "Walden", ("MOBI",)))
        if path.startswith("/opds/search?"):
            return "x", feed(book(30, "Found for " + user))
        if path == "/opds/readbooks":
            return "x", feed(*[book(n, "r") for n in self.read])
        if path.startswith("/opds/cover/"):
            return "image/jpeg", b"JPEG-" + user.encode()
        raise AssertionError(path)

    def session(self, account):
        def post(path, fields=None):
            self.posts.append(path)
            if path == "/shelf/create":
                self.created = (account[0], fields)
                self.has_shelf = True
                return 302
            if path.startswith("/shelf/add/"):
                return self.add_status
            if path.startswith("/shelf/remove/"):
                return self.remove_status
            return 200
        return post


class ShelfTests(unittest.TestCase):
    def setUp(self):
        self.web = FakeWeb()
        self.now = 1000.0
        self.shelf = CalibreShelf("http://calibre:8083", accounts=lambda: ACCOUNTS,
                                  web=self.web, clock=lambda: self.now)

    def test_each_person_sees_only_their_own_reading_shelf(self):
        ann = self.shelf.card("Ann@Example.com")
        bob = self.shelf.card("bob@example.com")
        self.assertEqual([b["title"] for b in ann["reading"]], ["Dracula"])
        self.assertEqual([b["title"] for b in bob["reading"]], ["Emma"])
        self.assertEqual(ann["reading"][0], {
            "id": 1, "title": "Dracula", "author": "A, B", "format": "epub",
            "cover": "/api/shelves/calibre/cover/1"})
        self.assertEqual(ann["added"][0]["format"], "")
        self.assertRegex(ann["seed"], r"^[0-9a-f]{8}$")
        self.assertNotIn("count", ann)
        self.assertNotIn("pw-a", json.dumps(ann))

    def test_no_sign_in_means_no_card_and_no_calls(self):
        self.assertEqual(self.shelf.card("eve@example.com"), {"ok": True, "available": False})
        self.assertEqual(self.shelf.card(""), {"ok": True, "available": False})
        self.assertEqual(self.web.calls, [])

    def test_a_failure_is_cached_and_a_later_one_keeps_the_last_card(self):
        self.web.fail = "http_401"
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

    def test_covers_only_for_books_on_this_persons_card(self):
        self.assertEqual(self.shelf.cover("ann@example.com", 1), (b"JPEG-ann", "image/jpeg"))
        self.assertIsNone(self.shelf.cover("ann@example.com", 2))
        self.assertIsNone(self.shelf.cover("eve@example.com", 1))

    def test_a_cover_uses_the_card_already_held_however_old(self):
        self.shelf.card("ann@example.com")
        self.web.calls.clear()
        self.now += 3600
        self.assertIsNotNone(self.shelf.cover("ann@example.com", 1))
        self.assertIsNotNone(self.shelf.cover("ann@example.com", 7))
        self.assertEqual([path for _, path in self.web.calls], ["/opds/cover/1", "/opds/cover/7"])

    def test_requests_arriving_together_read_calibre_once(self):
        release = threading.Event()
        read = self.web.get

        def slow(account, path, max_bytes=0):
            release.wait(5)
            return read(account, path, max_bytes)

        self.web.get = slow
        workers = [threading.Thread(target=self.shelf.card, args=("ann@example.com",))
                   for _ in range(5)]
        for worker in workers:
            worker.start()
        release.set()
        for worker in workers:
            worker.join(5)
        self.assertEqual([path for _, path in self.web.calls].count("/opds/shelfindex"), 1)

    def test_search_asks_calibre_as_that_person_with_the_text_encoded(self):
        reply = self.shelf.search("ann@example.com", "  time & tide ")
        self.assertEqual([b["title"] for b in reply["books"]], ["Found for ann"])
        self.assertEqual(self.web.calls, [("ann", "/opds/search?query=time+%26+tide")])
        self.assertNotIn("pw-a", json.dumps(reply))

    def test_search_needs_a_sign_in_and_text_and_reports_failure(self):
        self.assertEqual(self.shelf.search("eve@example.com", "x"), {"ok": True, "available": False})
        self.assertEqual(self.shelf.search("ann@example.com", "  ")["books"], [])
        self.assertEqual(self.web.calls, [])
        self.web.fail = "network"
        self.assertFalse(self.shelf.search("ann@example.com", "x")["available"])

    def test_a_found_books_cover_is_only_for_the_person_who_searched(self):
        self.assertIsNone(self.shelf.cover("ann@example.com", 30))
        self.shelf.search("ann@example.com", "x")
        self.assertIsNotNone(self.shelf.cover("ann@example.com", 30))
        self.assertIsNone(self.shelf.cover("bob@example.com", 30))

    def test_finished_marks_read_then_removes(self):
        self.assertEqual(self.shelf.take_off("ann@example.com", 1, True), "ok")
        self.assertEqual(self.web.posts, ["/ajax/toggleread/1", "/shelf/remove/5/1"])

    def test_finished_never_toggles_a_read_book_back_to_unread(self):
        self.web.read = {1}
        self.assertEqual(self.shelf.take_off("ann@example.com", 1, True), "ok")
        self.assertEqual(self.web.posts, ["/shelf/remove/5/1"])

    def test_remove_does_not_touch_the_read_mark(self):
        self.assertEqual(self.shelf.take_off("ann@example.com", 1, False), "ok")
        self.assertEqual(self.web.posts, ["/shelf/remove/5/1"])

    def test_only_the_persons_reading_books_can_be_changed(self):
        self.assertEqual(self.shelf.take_off("ann@example.com", 2, True), "not_found")
        self.assertEqual(self.shelf.take_off("eve@example.com", 1, True), "not_found")
        self.assertEqual(self.web.posts, [])
        self.web.remove_status = 403
        self.assertEqual(self.shelf.take_off("ann@example.com", 1, False), "unavailable")

    def test_opening_a_shown_book_adds_it_to_reading_once(self):
        self.shelf.card("ann@example.com")
        self.assertEqual(self.shelf.start("ann@example.com", 7), "ok")
        self.assertEqual(self.web.posts, ["/shelf/add/5/7"])
        self.assertEqual(self.shelf.start("ann@example.com", 1), "ok")  # already there
        self.assertEqual(self.web.posts, ["/shelf/add/5/7"])

    def test_a_missing_reading_shelf_is_made_private_first(self):
        self.web.has_shelf = False
        self.assertEqual(self.shelf.start("ann@example.com", 7), "ok")
        self.assertEqual(self.web.posts, ["/shelf/create", "/shelf/add/5/7"])
        self.assertEqual(self.web.created, ("ann", {"title": "Reading"}))

    def test_only_a_book_this_person_was_shown_can_be_added(self):
        self.assertEqual(self.shelf.start("ann@example.com", 999), "not_found")
        self.assertEqual(self.shelf.start("eve@example.com", 7), "not_found")
        self.assertEqual(self.web.posts, [])
        self.web.add_status = 403
        self.assertEqual(self.shelf.start("ann@example.com", 7), "unavailable")

    def test_the_latest_addition_to_reading_comes_first(self):
        self.web.reading["ann"] = [(1, "Dracula"), (3, "Middlemarch")]
        self.assertEqual([b["id"] for b in self.shelf.card("ann@example.com")["reading"]], [3, 1])

    def test_a_document_type_is_refused(self):
        with self.assertRaises(Unavailable):
            module._feed(b'<!DOCTYPE x [<!ENTITY a "b">]><feed/>')

    def test_bad_credential_entries_are_dropped(self):
        raw = json.dumps({"A@x.io": {"username": "a", "password": "p"}, "b@x.io": "p",
                          "c@x.io": {"username": "c:d", "password": "p"}})
        self.assertEqual(parse_accounts(raw), {"a@x.io": ("a", "p")})
        self.assertEqual(parse_accounts("nope"), {})

    def test_routes_act_for_the_signed_in_person(self):
        class Security:
            def dashboard_session_email(self):
                return "ann@example.com"

        app = Flask(__name__)
        register_calibre_shelf_routes(app, {"shelf": self.shelf, "security": Security()})
        client = app.test_client()
        self.assertEqual(client.get("/api/shelves/calibre/card").get_json()["reading"][0]["id"], 1)
        self.assertEqual(client.get("/api/shelves/calibre/search?q=x").get_json()["books"][0]["id"], 30)
        self.assertEqual(client.get("/api/shelves/calibre/cover/2").status_code, 404)
        self.assertEqual(client.post("/api/shelves/calibre/books/2/remove").status_code, 404)
        self.assertEqual(client.post("/api/shelves/calibre/books/1/finished").status_code, 200)
        self.assertEqual(client.get("/api/shelves/calibre/books/1/remove").status_code, 405)
        self.assertEqual(client.post("/api/shelves/calibre/books/7/reading").status_code, 200)
        self.assertEqual(client.get("/api/shelves/calibre/books/7/reading").status_code, 405)
        self.assertIn("kotibot_calibre_bootstrap", app.extensions)


class WebSessionTests(unittest.TestCase):
    def test_the_action_token_comes_from_the_profile_page(self):
        seen = []

        class Web(module.CalibreWeb):
            def _send(self, path, *, headers, data=None, max_bytes=0):
                seen.append((path, headers.get("X-CSRFToken")))

                class Headers:
                    def get_all(self, name):
                        return ["session=s; HttpOnly"]

                page = b'<input type="hidden" name="csrf_token" value="t-%d">' % len(seen)
                return (302 if path == "/login" and data else 200), Headers(), page

        post = Web("http://calibre:8083").session(("ann", "pw"))
        post("/shelf/remove/5/1")
        self.assertEqual([path for path, _ in seen], ["/login", "/login", "/me", "/shelf/remove/5/1"])
        self.assertEqual(seen[-1][1], "t-3")


class AccountScriptTests(unittest.TestCase):
    def test_adds_replaces_and_removes_one_person(self):
        text = setter.merge("", "a@x.io", "a", "p1")
        text = setter.merge(text, "b@x.io", "b", "p2")
        text = setter.merge(text, "a@x.io", "a", "p3")
        self.assertEqual(parse_accounts(text), {"a@x.io": ("a", "p3"), "b@x.io": ("b", "p2")})
        self.assertEqual(list(parse_accounts(setter.merge(text, "a@x.io", "", ""))), ["b@x.io"])

    def test_the_file_is_private(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "calibre-accounts")
            setter.write(path, "{}\n", owner=None)
            self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
            self.assertEqual(os.listdir(folder), ["calibre-accounts"])


class ExtraListTests(unittest.TestCase):
    def setUp(self):
        self.web = FakeWeb()
        get = self.web.get

        def with_shelves(account, path, max_bytes=0):
            if path == "/opds/shelfindex":
                self.web.calls.append((account[0], path))
                return "x", feed(shelf_entry(5, "Reading"), shelf_entry(6, "Sea stories"))
            if path == "/opds/shelf/6":
                return "x", feed(book(40, "Moby-Dick"))
            if path == "/opds/hot":
                raise Unavailable("http_404")
            if path == "/opds/rated":
                return "x", feed(book(41, "Persuasion"))
            return get(account, path, max_bytes)

        self.web.get = with_shelves
        self.shelf = CalibreShelf("http://calibre:8083", accounts=lambda: ACCOUNTS, web=self.web,
                                  clock=lambda: 1000.0)

    def test_shelves_show_a_book_and_leave_reading_out(self):
        more = self.shelf.card("ann@example.com", ("shelves",))["more"]
        self.assertEqual(more["shelves"], [{
            "kind": "shelf", "id": 6, "title": "Sea stories", "author": "", "format": "",
            "cover": "/api/shelves/calibre/cover/40", "book": 40}])
        self.assertIsNotNone(self.shelf.cover("ann@example.com", 40))

    def test_a_view_this_person_does_not_have_is_an_empty_list(self):
        card = self.shelf.card("ann@example.com", ("top", "hot"))
        self.assertEqual([b["title"] for b in card["more"]["top"]], ["Persuasion"])
        self.assertEqual(card["more"]["hot"], [])
        self.assertTrue(card["available"])
        self.assertIsNotNone(self.shelf.cover("ann@example.com", 41))



if __name__ == "__main__":
    unittest.main()