import io
import unittest
from urllib.parse import parse_qs, urlsplit

from flask import Flask

from subsystems.documents.wiki_search import WikiSearch, register_wiki_search_routes


def reply(items):
    return f'<?xml version="1.0"?><rss version="2.0"><channel>{items}</channel></rss>'.encode()


ITEM = ('<item><title>Moon &amp; tides</title><link>/wiki/content/one/A/Moon</link>'
        '<description>The <b>Moon</b> drives tides</description><book><title>Sample</title></book></item>')


class Opener:
    def __init__(self, body):
        self.body, self.asked = body, []

    def open(self, address, timeout):
        self.asked.append(address)
        if isinstance(self.body, Exception):
            raise self.body
        return io.BytesIO(self.body)


class WikiSearchTests(unittest.TestCase):
    def test_reads_titles_snippets_and_article_addresses_from_every_english_book(self):
        opener = Opener(reply(ITEM))
        found = WikiSearch("http://172.18.0.1:8004", opener).search("  moon &tides ")
        self.assertEqual(found["items"], [{"title": "Moon & tides", "path": "/wiki/content/one/A/Moon",
                                           "snippet": "The Moon drives tides", "book": "Sample"}])
        asked = urlsplit(opener.asked[0])
        self.assertEqual(asked.path, "/wiki/search")
        self.assertEqual(parse_qs(asked.query)["books.filter.lang"], ["eng"])
        self.assertEqual(parse_qs(asked.query)["pattern"], ["moon &tides"])

    def test_only_article_addresses_are_passed_on(self):
        bad = "".join(f"<item><title>x</title><link>{link}</link></item>" for link in
                      ("https://example.com/a", "javascript:alert(1)", "//example.com", "/wiki/content/a/../../x"))
        self.assertEqual(WikiSearch("http://kiwix", Opener(reply(bad))).search("x")["items"], [])

    def test_off_empty_and_failing(self):
        self.assertFalse(WikiSearch("").search("moon")["available"])
        opener = Opener(reply(ITEM))
        self.assertEqual(WikiSearch("http://kiwix", opener).search(" ")["items"], [])
        self.assertEqual(opener.asked, [])
        for body in (OSError(), b"<html>", b'<!DOCTYPE x><rss/>'):
            with self.assertLogs("subsystems.documents.wiki_search", "WARNING"):
                self.assertEqual(WikiSearch("http://kiwix", Opener(body)).search("moon")["reason"], "unavailable")

    def test_route_is_not_cached(self):
        app = Flask(__name__)
        register_wiki_search_routes(app, {"wiki": WikiSearch("http://kiwix", Opener(reply(ITEM)))})
        response = app.test_client().get("/api/wiki/search?q=moon")
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        self.assertEqual(len(response.get_json()["items"]), 1)


if __name__ == "__main__":
    unittest.main()
