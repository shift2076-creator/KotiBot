"""KotiBot search's Wiki results, read from Kiwix.

Off unless ``KOTIBOT_WIKI_URL`` is set. Kiwix needs no sign-in; KotiBot asks it over the Compose bridge so the
browser stays on KotiBot's own origin. What is searched for is neither kept nor logged.
"""

from __future__ import annotations

import logging
import os
import re
from urllib import parse as urlparse
from urllib import request as urlrequest
from xml.etree import ElementTree

from flask import jsonify, request

from subsystems.media.jellyfin_shelf import normalize_base_url


LOGGER = logging.getLogger(__name__)

URL_ENVIRONMENT = "KOTIBOT_WIKI_URL"
# Kiwix serves under this path (its --urlRootLocation).
ROOT = "/wiki"
RESULTS = 10
QUERY_MAX = 100
TITLE_MAX = 200
SNIPPET_MAX = 300
# The first search of a large ZIM after a restart reads its index from disk.
TIMEOUT_SECONDS = 15
MAX_BYTES = 1024 * 1024

# Only an article address on Kiwix itself is handed to the browser.
_PATH = re.compile(r"/wiki/content/[^\s\\?#]{1,600}")


class _NoRedirect(urlrequest.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _text(value, limit):
    return " ".join(str(value or "").split())[:limit]


def results(body):
    """The articles in one Kiwix search reply. A document type is refused, so no entity can expand."""
    if len(body) > MAX_BYTES or b"<!DOCTYPE" in body or b"<!ENTITY" in body:
        raise ValueError("bad_reply")

    found = []

    for item in ElementTree.fromstring(body).iter("item"):
        title = _text(item.findtext("title"), TITLE_MAX)
        path = str(item.findtext("link") or "").strip()
        snippet = item.find("description")

        if title and _PATH.fullmatch(path) and "/../" not in path:
            found.append({
                "title": title,
                "path": path,
                "snippet": _text("".join(snippet.itertext()), SNIPPET_MAX) if snippet is not None else "",
                "book": _text(item.findtext("book/title"), TITLE_MAX),
            })

    return found[:RESULTS]


class WikiSearch:
    def __init__(self, base_url, opener=None):
        self.base_url = base_url
        self._opener = opener or urlrequest.build_opener(_NoRedirect)

    def search(self, query):
        if not self.base_url:
            return {"ok": True, "available": False}

        text = _text(query, QUERY_MAX)

        if not text:
            return {"ok": True, "available": True, "items": []}

        # Every English book; Kiwix will not search books of different languages together.
        address = f"{self.base_url}{ROOT}/search?" + urlparse.urlencode(
            {"books.filter.lang": "eng", "pattern": text, "format": "xml", "pageLength": RESULTS})

        try:
            with self._opener.open(address, timeout=TIMEOUT_SECONDS) as response:
                items = results(response.read(MAX_BYTES + 1))
        except (OSError, ValueError, ElementTree.ParseError):
            LOGGER.warning("Wiki search did not answer")

            return {"ok": True, "available": False, "reason": "unavailable"}

        return {"ok": True, "available": True, "items": items}


def register_wiki_search_routes(app, context=None):
    context = context or {}
    wiki = context.get("wiki") or WikiSearch(normalize_base_url(os.environ.get(URL_ENVIRONMENT, "")))

    @app.route("/api/wiki/search", methods=["GET"])
    def api_wiki_search():
        response = jsonify(wiki.search(request.args.get("q", "")))
        response.headers["Cache-Control"] = "no-store"

        return response
