"""Calibre-Web "Library" card for the dashboard Home page.

Each KotiBot user sees only their own books. KotiBot holds one Calibre-Web
sign-in per KotiBot user (a protected credential, never in the browser, the repo
or the log) and calls Calibre-Web as that person, so Calibre-Web decides what
each may see. A user with no sign-in gets no card; there is no shared fallback.

Reading comes from the OPDS feeds: the person's own shelf named "Reading",
"recently added" and search. Adding to Reading (which makes the shelf if there
is none), Finished and Remove have no OPDS call, so they sign in to the web app
for that one action.

The card is off unless ``KOTIBOT_CALIBRE_URL`` is set. Every failure yields an
"unavailable" answer; no failure detail, URL or credential reaches the browser
or the log.
"""

from __future__ import annotations

import base64
from collections import OrderedDict
import hashlib
import json
import logging
import os
import re
import time
from threading import Lock, Thread
from urllib import error as urlerror
from urllib import parse as urlparse
from urllib import request as urlrequest
from xml.etree import ElementTree

from flask import Response, jsonify, request

from server_core import app_sign_ins
from server_core.credentials import CredentialMissingError
from subsystems.media.jellyfin_shelf import normalize_base_url
from subsystems.media.shelf_lists import ShelfLists, wanted_lists


LOGGER = logging.getLogger(__name__)

URL_ENVIRONMENT = "KOTIBOT_CALIBRE_URL"
ACCOUNTS_CREDENTIAL = "calibre-accounts"
READING_SHELF = "reading"

READING_LIMIT = 12
ADDED_LIMIT = 12
CACHE_SECONDS = 30
STALE_SECONDS = 6 * 60 * 60
TIMEOUT_SECONDS = 6
MAX_BYTES = 4 * 1024 * 1024
MAX_COVER_BYTES = 2 * 1024 * 1024
MAX_PAGES = 50
MAX_CACHE_ENTRIES = 64
COVER_CACHE_ENTRIES = 48
SEARCH_LIMIT = 24
# The card's extra categories. All but the shelves are one Calibre-Web feed each.
LIST_FEEDS = {"read": "/opds/readbooks", "top": "/opds/rated", "hot": "/opds/hot", "discover": "/opds/discover"}
EXTRA_LISTS = ("shelves", *LIST_FEEDS)
# Longer than the card's own lists: the shelves are several reads, and Discover is a new random pick each time.
LIST_SECONDS = 600
QUERY_MAX = 80
# Search results whose covers may be asked for, remembered per person.
FOUND_ENTRIES = 240
TITLE_MAX = 200

COVER_ROUTE = "/api/shelves/calibre/cover/"
BOOKS_ROUTE = "/api/shelves/calibre/books/"

IMAGE_TYPES = frozenset({"image/jpeg", "image/png", "image/webp"})
# Formats Calibre-Web's own reader opens, best first.
READABLE = ("epub", "kepub", "pdf", "cbz", "cbr", "cbt", "djvu", "txt")

_ATOM = "{http://www.w3.org/2005/Atom}"
_SPACE = re.compile(r"\s+")
_BOOK_LINK = re.compile(r"/opds/(?:cover|download)/(\d+)(?:/|$)")
_SHELF_LINK = re.compile(r"/opds/shelf/(\d+)$")
_CSRF = re.compile(r'name="csrf_token"\s+value="([^"<>]{1,256})"')


class Unavailable(Exception):
    """A Calibre-Web request failed. Carries only a short reason code."""

    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


class _NoRedirect(urlrequest.HTTPRedirectHandler):
    """Never follow a redirect, so a sign-in cannot be sent elsewhere."""

    def redirect_request(self, *args, **kwargs):
        return None


def _text(value, limit):
    return _SPACE.sub(" ", str(value or "")).strip()[:limit]


def watermark_seed(username):
    """Fixed per person (from the user name, never the password): the layout of a card's watermark."""
    return hashlib.sha256(str(username).encode()).hexdigest()[:8]


def parse_accounts(raw):
    """{"email": {"username": ..., "password": ...}}; bad entries are dropped."""
    try:
        data = json.loads(raw or "{}")
    except ValueError:
        return {}

    if not isinstance(data, dict):
        return {}

    accounts = {}

    for email, entry in data.items():
        key = str(email or "").strip().lower()

        if not key or not isinstance(entry, dict):
            continue

        user, password = entry.get("username"), entry.get("password")

        if (isinstance(user, str) and isinstance(password, str)
                and user.strip() and ":" not in user and password):
            accounts[key] = (user.strip(), password)

    return accounts


def _read_accounts():
    return parse_accounts(app_sign_ins.read(ACCOUNTS_CREDENTIAL))


def _feed(body):
    """Parse one OPDS page. A document type is refused, so no entity can expand."""
    if b"<!DOCTYPE" in body or b"<!ENTITY" in body:
        raise Unavailable("bad_feed")

    try:
        return ElementTree.fromstring(body)
    except ElementTree.ParseError:
        raise Unavailable("bad_feed") from None


def _next_path(root):
    """The next page as "?offset=N", or ""."""
    for link in root.findall(_ATOM + "link"):
        if link.get("rel") == "next":
            query = urlparse.urlsplit(link.get("href", "")).query

            if re.fullmatch(r"offset=\d{1,7}", query):
                return "?" + query

    return ""


def shelf_link(entry):
    """The shelf number an entry of the shelf list points at, or 0."""
    for link in entry.findall(_ATOM + "link"):
        found = _SHELF_LINK.search(link.get("href", ""))

        if found:
            return int(found.group(1))

    return 0


def map_book(entry):
    """Reduce one OPDS entry to what the card shows, or None."""
    book_id = 0
    formats = []
    has_cover = False

    for link in entry.findall(_ATOM + "link"):
        found = _BOOK_LINK.search(link.get("href", ""))

        if not found:
            continue

        book_id = int(found.group(1))

        if "/opds/cover/" in link.get("href", ""):
            has_cover = True
        else:
            formats.append(str(link.get("title", "")).lower())

    title = _text(entry.findtext(_ATOM + "title"), TITLE_MAX)

    if not book_id or not title:
        return None

    authors = [_text(a.findtext(_ATOM + "name"), 80) for a in entry.findall(_ATOM + "author")]
    chosen = next((name for name in READABLE if name in formats), "")

    return {
        "id": book_id,
        "title": title,
        # Calibre writes a "|" inside an author's name for a comma.
        "author": ", ".join(a.replace("|", ",") for a in authors if a)[:TITLE_MAX],
        "format": chosen,
        "cover": f"{COVER_ROUTE}{book_id}" if has_cover else "",
    }


class CalibreWeb:
    """The HTTP calls, as one signed-in person. Nothing is kept between calls."""

    def __init__(self, base_url, opener=None):
        self.base_url = base_url
        self._opener = opener or urlrequest.build_opener(_NoRedirect)

    def _send(self, path, *, headers, data=None, max_bytes=MAX_BYTES):
        request = urlrequest.Request(self.base_url + path, data=data, headers=headers,
                                     method="POST" if data is not None else "GET")

        try:
            response = self._opener.open(request, timeout=TIMEOUT_SECONDS)
        except urlerror.HTTPError as problem:
            response = problem
        except (urlerror.URLError, OSError, ValueError):
            raise Unavailable("network") from None

        try:
            with response:
                body = response.read(max_bytes + 1)
                status = response.getcode()
                found = response.headers
        except OSError:
            raise Unavailable("network") from None

        if len(body) > max_bytes:
            raise Unavailable("too_large")

        return status, found, body

    def get(self, account, path, max_bytes=MAX_BYTES):
        """GET with the person's sign-in. Returns (content type, body)."""
        token = base64.b64encode(f"{account[0]}:{account[1]}".encode()).decode()
        status, headers, body = self._send(
            path, headers={"Authorization": f"Basic {token}"}, max_bytes=max_bytes)

        if status != 200:
            raise Unavailable(f"http_{status}")

        return str(headers.get("Content-Type") or "").split(";")[0].strip().lower(), body

    def session(self, account):
        """Sign in to the web app. Returns post(path, fields) -> HTTP status."""
        cookies = {}

        def call(path, fields=None, extra=None):
            headers = dict(extra or {})

            if cookies:
                headers["Cookie"] = "; ".join(f"{k}={v}" for k, v in cookies.items())

            data = None

            if fields is not None:
                data = urlparse.urlencode(fields).encode()
                headers["Content-Type"] = "application/x-www-form-urlencoded"

            status, found, body = self._send(path, headers=headers, data=data)

            for line in found.get_all("Set-Cookie") or []:
                name, _, value = line.split(";")[0].partition("=")
                cookies[name.strip()] = value.strip()

            return status, body.decode("utf-8", "replace")

        def csrf(path):
            _, page = call(path)
            found = _CSRF.search(page)

            if not found:
                raise Unavailable("no_form")

            return found.group(1)

        status, _ = call("/login", {"username": account[0], "password": account[1],
                                    "csrf_token": csrf("/login")})

        if status != 302:
            raise Unavailable("sign_in")

        # The profile page carries a form for every signed-in person; other pages only for some roles.
        token = csrf("/me")

        def post(path, fields=None):
            return call(path, fields or {}, {"X-CSRFToken": token, "X-Requested-With": "XMLHttpRequest"})[0]

        return post


class CalibreShelf:
    def __init__(self, base_url, *, accounts=None, web=None, clock=time.monotonic):
        self.base_url = base_url
        self._accounts = accounts or _read_accounts
        self._web = web or CalibreWeb(base_url)
        self._clock = clock
        self._lock = Lock()
        self._action_lock = Lock()
        self._cards = {}
        self._covers = OrderedDict()
        self._fetching = {}
        self._searching = {}
        self._found = {}
        self._lists_held = ShelfLists(clock, LIST_SECONDS, Unavailable, self._note)
        self._warming = set()
        self._last_reason = ""

    def account_for(self, email):
        key = str(email or "").strip().lower()

        if not key or not self.base_url:
            return None

        try:
            return self._accounts().get(key)
        except (CredentialMissingError, RuntimeError):
            return None

    @staticmethod
    def _key(account):
        return hashlib.sha256("\0".join(account).encode()).hexdigest()

    # -- reading -----------------------------------------------------------

    def _pages(self, account, path):
        """Every page of one feed, bounded."""
        extra = ""

        for _ in range(MAX_PAGES):
            root = _feed(self._web.get(account, path + extra)[1])
            yield root
            extra = _next_path(root)

            if not extra:
                return

    def _reading_shelf(self, account):
        """The id of the person's own shelf named Reading, or 0.

        A public shelf is listed with a "(Public)" suffix, so it never matches.
        """
        for root in self._pages(account, "/opds/shelfindex"):
            for entry in root.findall(_ATOM + "entry"):
                if _text(entry.findtext(_ATOM + "title"), 80).lower() != READING_SHELF:
                    continue

                if shelf_link(entry):
                    return shelf_link(entry)

        return 0

    def _books(self, account, path, limit):
        root = _feed(self._web.get(account, path)[1])
        books = [map_book(entry) for entry in root.findall(_ATOM + "entry")]

        return [book for book in books if book][:limit]

    def _shelf_books(self, account, shelf):
        """Every book on a shelf, the latest addition first (Calibre-Web lists the oldest first)."""
        books = [map_book(entry) for root in self._pages(account, f"/opds/shelf/{shelf}")
                 for entry in root.findall(_ATOM + "entry")]

        return [book for book in books if book][::-1]

    def _optional(self, call, fallback):
        # A person without the "recently added" view still gets the rest of the card.
        try:
            return call()
        except Unavailable as problem:
            if problem.reason in ("http_403", "http_404"):
                return fallback

            raise

    def _fresh(self, account):
        shelf = self._reading_shelf(account)
        reading = self._shelf_books(account, shelf)[:READING_LIMIT] if shelf else []
        added = self._optional(lambda: self._books(account, "/opds/new", ADDED_LIMIT), [])

        return {"ok": True, "available": True, "reading": reading, "added": added,
                "seed": watermark_seed(account[0])}

    def _note(self, reason):
        # Log only transitions, never details.
        if reason != self._last_reason:
            self._last_reason = reason

            if reason:
                LOGGER.warning("Calibre-Web card unavailable: %s", reason)

    def _remember(self, key, payload):
        with self._lock:
            if key not in self._cards and len(self._cards) >= MAX_CACHE_ENTRIES:
                self._cards.pop(next(iter(self._cards)))

            self._cards[key] = (self._clock(), payload)

    def _shelves(self, account):
        """The person's other shelves and the public ones, each with its first book's cover."""
        root = _feed(self._web.get(account, "/opds/shelfindex")[1])
        shelves = []

        for entry in root.findall(_ATOM + "entry"):
            number, title = shelf_link(entry), _text(entry.findtext(_ATOM + "title"), TITLE_MAX)

            # The Reading shelf is what the card already shows.
            if not number or not title or title.lower() == READING_SHELF:
                continue

            books = self._optional(lambda: self._books(account, f"/opds/shelf/{number}", SEARCH_LIMIT), [])
            first = next((book for book in books if book["cover"]), None)
            shelves.append({"kind": "shelf", "id": number, "title": title, "author": "", "format": "",
                            "cover": first["cover"] if first else "", "book": first["id"] if first else 0})

            if len(shelves) >= ADDED_LIMIT:
                break

        return shelves

    def _list_items(self, account, key, name):
        """One extra category; its covers may be fetched from now on."""
        if name == "shelves":
            items = self._optional(lambda: self._shelves(account), [])
            ids = [shelf["book"] for shelf in items if shelf["book"]]
        else:
            items = self._optional(lambda: self._books(account, LIST_FEEDS[name], ADDED_LIMIT), [])
            ids = [book["id"] for book in items]

        with self._lock:
            self._remember_found(key, ids)

        return items

    def _remember_found(self, key, ids):
        """Books whose covers may be asked for. The caller holds the lock."""
        seen = self._found.setdefault(key, OrderedDict())

        for book_id in ids:
            seen.pop(book_id, None)
            seen[book_id] = True

        while len(seen) > FOUND_ENTRIES:
            seen.popitem(last=False)

    def card(self, email, lists=()):
        account = self.account_for(email)
        payload = self._card(email)

        if not account or not lists or not payload.get("available"):
            return payload

        key = self._key(account)

        return {**payload, "more": {
            name: self._lists_held.get(key, name, lambda name=name: self._list_items(account, key, name))
            for name in lists}}

    def _card(self, email):
        account = self.account_for(email)

        if not account:
            return {"ok": True, "available": False}

        key = self._key(account)

        with self._lock:
            fetching = self._fetching.setdefault(key, Lock())

        # One read of Calibre-Web at a time per person; the others wait for its answer.
        with fetching:
            with self._lock:
                hit = self._cards.get(key)

            if hit and self._clock() - hit[0] < CACHE_SECONDS:
                return hit[1]

            try:
                payload = self._fresh(account)
                self._note("")
            except Unavailable as problem:
                self._note(problem.reason)
                payload = (hit[1] if hit and hit[1].get("available")
                           else {"ok": True, "available": False, "reason": "unavailable"})

            # Failures are cached too, so a wrong password is not retried on every poll.
            self._remember(key, payload)

            return payload

    def bootstrap(self, email):
        """The card for the Home HTML, from the cache only; never waits on Calibre-Web."""
        account = self.account_for(email)

        if not account:
            return {"ready": True, "available": False}

        key = self._key(account)

        with self._lock:
            hit = self._cards.get(key)

            if key not in self._warming and (not hit or self._clock() - hit[0] >= CACHE_SECONDS):
                self._warming.add(key)
                Thread(target=self._warm, args=(email, key), name="calibre-warm", daemon=True).start()

        if hit and self._clock() - hit[0] < STALE_SECONDS:
            return {"ready": True, **hit[1]}

        return {"ready": False}

    def _warm(self, email, key):
        try:
            self.card(email)
        except Exception:
            LOGGER.exception("Calibre-Web warm-up failed")
        finally:
            with self._lock:
                self._warming.discard(key)

    def search(self, email, query):
        """Books Calibre-Web finds for this person. Nothing typed is kept or logged."""
        account = self.account_for(email)

        if not account:
            return {"ok": True, "available": False}

        text = _text(query, QUERY_MAX)

        if not text:
            return {"ok": True, "available": True, "books": []}

        key = self._key(account)

        with self._lock:
            searching = self._searching.setdefault(key, Lock())

        # One search at a time per person, so they cannot fill the request threads.
        with searching:
            try:
                books = self._books(
                    account, "/opds/search?" + urlparse.urlencode({"query": text}), SEARCH_LIMIT)
            except Unavailable as problem:
                self._note(problem.reason)

                return {"ok": True, "available": False, "reason": "unavailable"}

        with self._lock:
            self._remember_found(key, [book["id"] for book in books])

        return {"ok": True, "available": True, "books": books}

    def _was_shown(self, email, account, book_id):
        """True for a book on this person's card or in their recent search results."""
        with self._lock:
            hit = self._cards.get(self._key(account))

            if book_id in self._found.get(self._key(account), ()):
                return True

        # Checked against the card already held, however old: reading Calibre-Web
        # again for each cover tied up the server's request threads.
        payload = hit[1] if hit and self._clock() - hit[0] < STALE_SECONDS else self.card(email)

        return bool(payload.get("available")) and book_id in {
            book["id"] for book in payload["reading"] + payload["added"]}

    def cover(self, email, book_id):
        """(bytes, content type) for a book on this person's card or in their search results, or None."""
        account = self.account_for(email)

        if not account:
            return None

        if not self._was_shown(email, account, book_id):
            return None

        key = (self._key(account), book_id)

        with self._lock:
            hit = self._covers.get(key)

        if hit:
            return hit

        try:
            content_type, body = self._web.get(account, f"/opds/cover/{book_id}", MAX_COVER_BYTES)
        except Unavailable:
            return None

        if content_type not in IMAGE_TYPES or not body:
            return None

        with self._lock:
            self._covers[key] = (body, content_type)

            while len(self._covers) > COVER_CACHE_ENTRIES:
                self._covers.popitem(last=False)

        return body, content_type

    # -- actions -----------------------------------------------------------

    def _is_read(self, account, book_id):
        for root in self._pages(account, "/opds/readbooks"):
            for entry in root.findall(_ATOM + "entry"):
                book = map_book(entry)

                if book and book["id"] == book_id:
                    return True

        return False

    def start(self, email, book_id):
        """Put a book on this person's Reading shelf, making the shelf if they have none.

        Only a book KotiBot has shown this person can be added. Returns "ok",
        "not_found" or "unavailable".
        """
        account = self.account_for(email)

        if not account or not self._was_shown(email, account, book_id):
            return "not_found"

        with self._action_lock:
            try:
                shelf = self._reading_shelf(account)

                if shelf and book_id in {book["id"] for book in self._shelf_books(account, shelf)}:
                    return "ok"

                post = self._web.session(account)

                if not shelf:
                    # A private shelf: no "is_public" field. Calibre-Web redirects when it has made it.
                    if post("/shelf/create", {"title": "Reading"}) != 302:
                        raise Unavailable("create_shelf")

                    shelf = self._reading_shelf(account)

                    if not shelf:
                        raise Unavailable("create_shelf")

                if post(f"/shelf/add/{shelf}/{book_id}") != 204:
                    raise Unavailable("add")
            except Unavailable as problem:
                self._note(problem.reason)

                return "unavailable"

            with self._lock:
                self._cards.pop(self._key(account), None)

        return "ok"

    def take_off(self, email, book_id, finished):
        """Take a book off the Reading shelf; "finished" also marks it read.

        Only a book on this person's own Reading shelf can be changed. Returns
        "ok", "not_found" or "unavailable".
        """
        account = self.account_for(email)

        if not account:
            return "not_found"

        # One action at a time: Calibre-Web only offers a read *toggle*, so two
        # overlapping Finished calls could otherwise switch the mark off again.
        with self._action_lock:
            try:
                shelf = self._reading_shelf(account)

                if not shelf:
                    return "not_found"

                books = self._shelf_books(account, shelf)

                if book_id not in {book["id"] for book in books}:
                    return "not_found"

                mark = finished and not self._is_read(account, book_id)
                post = self._web.session(account)

                if mark and post(f"/ajax/toggleread/{book_id}") != 200:
                    raise Unavailable("mark_read")

                if post(f"/shelf/remove/{shelf}/{book_id}") != 204:
                    raise Unavailable("remove")
            except Unavailable as problem:
                self._note(problem.reason)

                return "unavailable"
            finally:
                with self._lock:
                    self._cards.pop(self._key(account), None)

        return "ok"


def register_calibre_shelf_routes(app, context=None):
    context = context or {}
    security = context.get("security")
    base_url = normalize_base_url(os.environ.get(URL_ENVIRONMENT, ""))

    if os.environ.get(URL_ENVIRONMENT, "").strip() and not base_url:
        LOGGER.warning("%s is not a plain http(s) address; the Library card is off", URL_ENVIRONMENT)

    shelf = context.get("shelf") or CalibreShelf(base_url)
    app.config["KOTIBOT_CALIBRE_SHELF"] = shelf

    def current_email():
        return security.dashboard_session_email() if security else ""

    @app.route("/api/shelves/calibre/card", methods=["GET"])
    def api_calibre_card():
        response = jsonify(shelf.card(current_email(), wanted_lists(request.args.get("lists"), EXTRA_LISTS)))
        response.headers["Cache-Control"] = "no-store"

        return response

    @app.route("/api/shelves/calibre/search", methods=["GET"])
    def api_calibre_search():
        response = jsonify(shelf.search(current_email(), request.args.get("q", "")))
        response.headers["Cache-Control"] = "no-store"

        return response

    @app.route(COVER_ROUTE + "<int:book_id>", methods=["GET"])
    def api_calibre_cover(book_id):
        found = shelf.cover(current_email(), book_id)

        if found is None:
            return jsonify({"ok": False, "error": "not_found"}), 404

        response = Response(found[0], mimetype=found[1])
        response.headers["Cache-Control"] = "private, max-age=300"

        return response

    def answer(outcome):
        if outcome == "ok":
            return jsonify({"ok": True})

        if outcome == "not_found":
            return jsonify({"ok": False, "error": "not_found"}), 404

        return jsonify({"ok": False, "error": "unavailable"}), 502

    def action(book_id, finished):
        return answer(shelf.take_off(current_email(), book_id, finished))

    @app.route(BOOKS_ROUTE + "<int:book_id>/reading", methods=["POST"])
    def api_calibre_reading(book_id):
        return answer(shelf.start(current_email(), book_id))

    @app.route(BOOKS_ROUTE + "<int:book_id>/finished", methods=["POST"])
    def api_calibre_finished(book_id):
        return action(book_id, True)

    @app.route(BOOKS_ROUTE + "<int:book_id>/remove", methods=["POST"])
    def api_calibre_remove(book_id):
        return action(book_id, False)

    app.extensions["kotibot_calibre_bootstrap"] = lambda: shelf.bootstrap(current_email())
