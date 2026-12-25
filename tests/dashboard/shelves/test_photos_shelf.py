import base64
from datetime import date
import importlib.util
import json
from pathlib import Path
import unittest

from flask import Flask

from subsystems.media.calibre_shelf import Unavailable
from subsystems.media.photos_shelf import (
    PhotosShelf, days_back, parse_tokens, photos_from, register_photos_shelf_routes, upload_path)

TODAY = date(2026, 12, 10)
EMAIL = "pat@example.com"
TOKEN = "test-token-not-real"


def row(photo_id, taken="2007-12-10T09:00:00+00:00", width=480, height=360):
    return {"id": photo_id, "title": "IMG", "taken_at": taken, "size_variants": {"small": {
        "url": f"https://kotibot.lan/photos/uploads/small/ab/{photo_id}.jpg", "width": width, "height": height}}}


class FakeLychee:
    def __init__(self, on_day=(), newest=(), albums=()):
        self.on_day, self.newest, self.albums = list(on_day), list(newest), list(albums)
        self.terms, self.fetched, self.fail = [], [], ""

    def search(self, token, terms, newest=False):
        if self.fail:
            raise Unavailable(self.fail)
        self.terms.append(terms)
        if terms.startswith("date:"):
            return {"photos": self.on_day if terms.startswith("date:2007-") else [], "albums": []}
        return {"photos": self.newest, "albums": self.albums}

    def albums_of(self, token, photo_id):
        return [{"id": "alb1", "title": "2007 12 Xmas"}]

    def image(self, path):
        self.fetched.append(path)
        return "image/jpeg", b"picture"


def shelf(web, today=TODAY):
    return PhotosShelf("http://photos", web=web, accounts=lambda: {EMAIL: TOKEN}, today=lambda: today)


class PhotosShelfTests(unittest.TestCase):
    def test_one_photo_from_this_day_is_shown_with_its_album(self):
        web = FakeLychee(on_day=[row("p1")], newest=[row("n1")])
        card = shelf(web).card(EMAIL)

        self.assertEqual(card["items"], [{
            "id": "p1", "title": "2007 12 Xmas", "takenAt": "2007-12-10", "ratio": 1.333,
            "image": "/api/shelves/photos/image/p1", "path": "/photos/gallery/alb1/p1"}])
        self.assertEqual([item["id"] for item in card["added"]], ["n1"])
        # Each past year is asked for today's date; this year is not.
        self.assertIn("date:2025-12-10 type:image", web.terms)
        self.assertNotIn("date:2026-12-10 type:image", web.terms)

    def test_a_new_day_is_read_again(self):
        web = FakeLychee(on_day=[row("p1")])
        day = [TODAY]
        held = PhotosShelf("http://photos", web=web, accounts=lambda: {EMAIL: TOKEN}, today=lambda: day[0])
        held.card(EMAIL)
        day[0] = date(2026, 12, 11)
        web.terms.clear()
        held.card(EMAIL)

        self.assertIn("date:2007-12-11 type:image", web.terms)

    def test_no_sign_in_means_no_card_and_a_failure_says_only_unavailable(self):
        web = FakeLychee()
        self.assertEqual(shelf(web).card("other@example.com"), {"ok": True, "available": False})
        web.fail = "sign_in"
        self.assertEqual(shelf(web).card(EMAIL), {"ok": True, "available": False, "reason": "unavailable"})

    def test_only_pictures_this_person_was_shown_are_fetched(self):
        web = FakeLychee(newest=[row("n1")])
        held = shelf(web)

        self.assertEqual(held.image(EMAIL, "n1"), (b"picture", "image/jpeg"))
        self.assertIsNone(held.image(EMAIL, "someone-elses"))
        self.assertEqual(web.fetched, ["small/ab/n1.jpg"])

    def test_search_gives_albums_then_photos_without_search_syntax(self):
        web = FakeLychee(newest=[row("n1")], albums=[{
            "id": "alb1", "title": "2007 12 Xmas", "thumb": {"thumb": "/photos/uploads/thumb/ab/t.jpg"}}])
        found = shelf(web).search(EMAIL, 'date:"Xmas"')

        self.assertEqual([item["path"] for item in found["items"]],
                         ["/photos/gallery/alb1", "/photos/gallery/alb1/n1"])
        self.assertEqual(web.terms, ["date Xmas"])

    def test_only_upload_files_are_ever_addressed(self):
        self.assertEqual(upload_path("https://kotibot.lan/photos/uploads/small/ab/x@2x.jpg"), "small/ab/x@2x.jpg")
        for bad in ("http://elsewhere/api/v2/UserManagement", "/uploads/../etc/passwd.jpg", "/uploads/a/b.php", None):
            self.assertEqual(upload_path(bad), "")
        self.assertEqual(photos_from([{"id": "x", "size_variants": {}}, "junk"]), [])

    def test_leap_day_and_token_file(self):
        self.assertEqual([day.year for day in days_back(date(2028, 2, 29), first=2019)], [2024, 2020])
        self.assertEqual(parse_tokens(json.dumps({"A@b.c": {"token": TOKEN}, "x@y.z": {"token": "has space here"}})),
                         {"a@b.c": TOKEN})
        self.assertEqual(parse_tokens("not json"), {})

    def test_routes(self):
        app = Flask(__name__)
        security = type("Security", (), {"dashboard_session_email": lambda self: EMAIL})()
        register_photos_shelf_routes(app, {"security": security, "shelf": shelf(FakeLychee(newest=[row("n1")]))})
        client = app.test_client()

        self.assertEqual(client.get("/api/shelves/photos/card").headers["Cache-Control"], "no-store")
        self.assertEqual(client.get("/api/shelves/photos/image/n1").data, b"picture")
        self.assertEqual(client.get("/api/shelves/photos/image/nope").status_code, 404)


class SetterTests(unittest.TestCase):
    def test_the_token_is_added_and_removed_on_one_line(self):
        path = Path(__file__).resolve().parents[3] / "deploy/stack/kotibot/set_photos_account.py"
        spec = importlib.util.spec_from_file_location("set_photos_account", path)
        setter = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(setter)

        saved = setter.merge("", EMAIL, TOKEN)
        self.assertEqual(saved.count("\n"), 1)
        self.assertEqual(parse_tokens(saved), {EMAIL: TOKEN})
        self.assertEqual(parse_tokens(setter.merge(saved, EMAIL, "")), {})


class QueryTests(unittest.TestCase):
    def test_the_term_is_sent_as_lychee_reads_it(self):
        from subsystems.media.photos_shelf import Lychee

        seen = []
        web = Lychee("http://photos")
        web._send = lambda path, headers, max_bytes=0: (seen.append((path, headers)) or (200, {}, b'{"photos": []}'))
        web.search(TOKEN, "type:image", newest=True)

        self.assertIn("terms=" + base64.b64encode(b"type:image").decode().replace("=", "%3D"), seen[0][0])
        self.assertIn("sorting_column=created_at&sorting_order=DESC", seen[0][0])
        self.assertEqual(seen[0][1]["Content-Type"], "application/json")


class ExtraListTests(unittest.TestCase):
    def test_highlighted_and_albums_are_read_only_when_asked_for(self):
        web = FakeLychee()
        asked = []
        picture = "http://lychee/uploads/thumb/ab/cover.jpg"
        web.highlighted = lambda token: asked.append("highlighted") or []
        web.albums = lambda token: asked.append("albums") or [
            {"id": "al1", "title": "Summer", "thumb": {"thumb": picture}}, {"title": "no id"}]
        shelf = PhotosShelf("http://lychee:8000", accounts=lambda: {"ann@example.com": "token-of-ann"}, web=web)
        self.assertNotIn("more", shelf.card("ann@example.com"))
        self.assertEqual(asked, [])
        more = shelf.card("ann@example.com", ("highlighted", "albums"))["more"]
        self.assertEqual(more["highlighted"], [])
        self.assertEqual(more["albums"], [{"id": "al1", "title": "Summer", "path": "/photos/gallery/al1",
                                           "image": "/api/shelves/photos/image/album-al1"}])
        self.assertEqual(sorted(asked), ["albums", "highlighted"])



if __name__ == "__main__":
    unittest.main()