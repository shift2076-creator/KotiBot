"""Lychee "Photo Album" card for the dashboard Home page: photos from this day, then the newest.

Each KotiBot user sees only what their own Photos account can see. KotiBot holds one Lychee
API token per KotiBot user (a protected credential, never in the browser, the repo or the log).
A user with no token gets no card; there is no shared fallback.

"On this day" asks Lychee for today's date in each past year. Lychee has an On This Day album,
but it counts undated photos by the day they were uploaded and takes "today" from its own clock,
so it is not used. The newest photos are a search sorted by upload time. Re-check these calls
when Lychee is upgraded.

The card is off unless ``KOTIBOT_PHOTOS_URL`` is set. Every failure yields an "unavailable"
answer; no failure detail, URL or token reaches the browser or the log.
"""

from __future__ import annotations

import base64
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from datetime import date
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

from flask import Response, jsonify, request

from server_core import app_sign_ins
from server_core.credentials import CredentialMissingError
from subsystems.media.arcade_shelf import _NoRedirect, _text
from subsystems.media.calibre_shelf import Unavailable
from subsystems.media.jellyfin_shelf import normalize_base_url
from subsystems.media.shelf_lists import ShelfLists, wanted_lists


LOGGER = logging.getLogger(__name__)

URL_ENVIRONMENT = "KOTIBOT_PHOTOS_URL"
ACCOUNTS_CREDENTIAL = "photos-accounts"

CACHE_SECONDS = 5 * 60
DAY_SECONDS = 60 * 60
STALE_SECONDS = 6 * 60 * 60
TIMEOUT_SECONDS = 15
MAX_BYTES = 8 * 1024 * 1024
MAX_IMAGE_BYTES = 4 * 1024 * 1024
MAX_CACHE_ENTRIES = 64
IMAGE_CACHE_ENTRIES = 96
ALLOWED_ENTRIES = 600
ALBUM_ENTRIES = 600
MISS_SECONDS = 5 * 60
TITLE_MAX = 120
QUERY_MAX = 80
# Lychee requests run side by side, but few enough to leave the Pi to do other things.
WORKERS = 4
# The oldest year looked in for "On this day".
FIRST_YEAR = 1990
ON_DAY_SHOWN = 24
ADDED_SHOWN = 30
SEARCH_ALBUMS = 16
SEARCH_PHOTOS = 8
HIGHLIGHTED_SHOWN = 30
ALBUMS_SHOWN = 30
EXTRA_LISTS = ("highlighted", "albums")

IMAGE_TYPES = frozenset({"image/jpeg", "image/png", "image/webp", "image/gif"})
IMAGE_ROUTE = "/api/shelves/photos/image/"
# The smallest copy that still looks sharp on a card, first.
SIZES = ("small", "small2x", "medium", "thumb2x", "thumb", "original")

_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")
_TOKEN = re.compile(r"[!-~]{8,512}")
# Only files under Lychee's uploads folder are ever fetched, whatever address Lychee writes in front of them.
_UPLOAD = re.compile(r"(?:^|/)uploads/((?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_-]+(?:@2x)?\.(?:jpe?g|png|webp|gif))(?:\?|$)", re.I)


def parse_tokens(raw):
    """{"email": {"token": ...}}; bad entries are dropped."""
    try:
        data = json.loads(raw or "{}")
    except ValueError:
        return {}

    if not isinstance(data, dict):
        return {}

    tokens = {}

    for email, entry in data.items():
        key = str(email or "").strip().lower()
        token = entry.get("token") if isinstance(entry, dict) else None

        if key and isinstance(token, str) and _TOKEN.fullmatch(token):
            tokens[key] = token

    return tokens


def _read_accounts():
    return parse_tokens(app_sign_ins.read(ACCOUNTS_CREDENTIAL))


def upload_path(url):
    """The path under uploads/ in one of Lychee's picture addresses, or ''."""
    found = _UPLOAD.search(url) if isinstance(url, str) else None

    return found.group(1) if found else ""


def _identifier(value):
    text = str(value or "")

    return text if _ID.fullmatch(text) else ""


def _photo(row):
    """One photo as {id, title, takenAt, ratio, path}, or None when it has no usable picture."""
    if not isinstance(row, dict):
        return None

    photo_id = _identifier(row.get("id"))
    sizes = row.get("size_variants") if isinstance(row.get("size_variants"), dict) else {}

    for name in SIZES:
        size = sizes.get(name) if isinstance(sizes.get(name), dict) else {}
        path = upload_path(size.get("url"))

        if not (photo_id and path):
            continue

        width, height = size.get("width"), size.get("height")
        ratio = width / height if isinstance(width, int) and isinstance(height, int) and width > 0 and height > 0 else 1

        return {
            "id": photo_id,
            "title": _text(row.get("title"), TITLE_MAX),
            "takenAt": str(row.get("taken_at") or "")[:10],
            "ratio": round(min(3.0, max(1 / 3, ratio)), 3),
            "path": path,
        }

    return None


def photos_from(rows):
    return [photo for photo in map(_photo, rows if isinstance(rows, list) else []) if photo]


def album_entries(rows, limit):
    """(what the card shows, pictures to allow) for Lychee's album rows."""
    albums, pictures = [], []

    for row in rows if isinstance(rows, list) else []:
        row = row if isinstance(row, dict) else {}
        album_id = _identifier(row.get("id"))

        if not album_id or len(albums) >= limit:
            continue

        thumb = row.get("thumb") if isinstance(row.get("thumb"), dict) else {}
        path = upload_path(thumb.get("thumb2x")) or upload_path(thumb.get("thumb"))
        item_id = f"album-{album_id}"[:64]

        if path:
            pictures.append((item_id, path))

        albums.append({
            "id": album_id, "title": _text(row.get("title"), TITLE_MAX),
            "image": IMAGE_ROUTE + item_id if path else "",
            "path": f"/photos/gallery/{album_id}",
        })

    return albums, pictures


def days_back(today, first=FIRST_YEAR):
    """Today's month and day in each earlier year, newest first (29 February only in leap years)."""
    days = []

    for year in range(today.year - 1, first - 1, -1):
        try:
            days.append(date(year, today.month, today.day))
        except ValueError:
            continue

    return days


class Lychee:
    """The HTTP calls, signed with one person's token. Nothing is kept between calls."""

    def __init__(self, base_url, opener=None):
        self.base_url = base_url
        self._opener = opener or urlrequest.build_opener(_NoRedirect)

    def _send(self, path, headers, max_bytes=MAX_BYTES):
        outgoing = urlrequest.Request(self.base_url + path, headers=headers)

        try:
            response = self._opener.open(outgoing, timeout=TIMEOUT_SECONDS)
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

    def _json(self, token, path, query=None):
        # Lychee wants both JSON headers even on a read.
        status, _, body = self._send(
            path + (f"?{urlparse.urlencode(query)}" if query else ""),
            {"Authorization": f"Bearer {token}", "Accept": "application/json", "Content-Type": "application/json"})

        # An unknown token is answered with 400.
        if status in (400, 401, 403):
            raise Unavailable("sign_in")

        if status != 200:
            raise Unavailable(f"http_{status}")

        try:
            return json.loads(body)
        except ValueError:
            raise Unavailable("bad_reply") from None

    def search(self, token, terms, newest=False):
        """{"photos": [...], "albums": [...]} for a search term, newest upload first when asked."""
        query = {"terms": base64.b64encode(terms.encode()).decode()}

        if newest:
            query.update(sorting_column="created_at", sorting_order="DESC")

        reply = self._json(token, "/api/v2/Search", query)

        if not isinstance(reply, dict) or not isinstance(reply.get("photos"), list):
            raise Unavailable("bad_reply")

        return reply

    def highlighted(self, token):
        """The first page of Lychee's Highlighted album, as this person sees it."""
        reply = self._json(token, "/api/v2/Album::photos", {"album_id": "highlighted"})

        if not isinstance(reply, dict) or not isinstance(reply.get("photos"), list):
            raise Unavailable("bad_reply")

        return reply["photos"]

    def albums(self, token):
        """This person's top albums, then the ones shared with them."""
        reply = self._json(token, "/api/v2/Albums")

        if not isinstance(reply, dict) or not isinstance(reply.get("albums"), list):
            raise Unavailable("bad_reply")

        shared = reply.get("shared_albums")

        return reply["albums"] + (shared if isinstance(shared, list) else [])

    def albums_of(self, token, photo_id):
        """The albums holding one photo."""
        reply = self._json(token, f"/api/v2/Photo/{photo_id}/albums")

        return reply if isinstance(reply, list) else []

    def image(self, path):
        """(content type, bytes) of a file under uploads/. These are served without a sign-in."""
        status, headers, body = self._send(f"/uploads/{path}", {}, max_bytes=MAX_IMAGE_BYTES)

        if status != 200:
            raise Unavailable(f"http_{status}")

        return str(headers.get("Content-Type") or "").split(";")[0].strip().lower(), body


class PhotosShelf:
    def __init__(self, base_url, *, accounts=None, web=None, clock=time.monotonic, today=date.today):
        self.base_url = base_url
        self._accounts = accounts or _read_accounts
        self._web = web or Lychee(base_url)
        self._clock = clock
        self._today = today
        self._lock = Lock()
        self._cards = {}
        self._days = {}
        self._albums = {}
        self._paths = {}
        self._images = OrderedDict()
        self._misses = {}
        self._fetching = {}
        self._searching = {}
        self._warming = set()
        self._last_reason = ""
        self._lists_held = ShelfLists(clock, CACHE_SECONDS, Unavailable, self._note)

    def account_for(self, email):
        key = str(email or "").strip().lower()

        if not key or not self.base_url:
            return None

        try:
            return self._accounts().get(key)
        except (CredentialMissingError, RuntimeError):
            return None

    @staticmethod
    def _key(token):
        return hashlib.sha256(token.encode()).hexdigest()

    def _album(self, token, key, photo_id):
        """(album id, album name) for a photo, remembered; ('', '') when it is in none this person sees."""
        with self._lock:
            hit = self._albums.get(key, {}).get(photo_id)

        if hit:
            return hit

        found = ("", "")

        for row in self._web.albums_of(token, photo_id):
            album_id = _identifier(row.get("id")) if isinstance(row, dict) else ""

            if album_id:
                found = (album_id, _text(row.get("title"), TITLE_MAX))
                break

        with self._lock:
            held = self._albums.setdefault(key, OrderedDict())
            held[photo_id] = found

            while len(held) > ALBUM_ENTRIES:
                held.popitem(last=False)

        return found

    def _allow(self, key, entries):
        """Remember which pictures this person has been shown; only those can be fetched."""
        with self._lock:
            held = self._paths.setdefault(key, OrderedDict())

            for item_id, path in entries:
                held.pop(item_id, None)
                held[item_id] = path

            while len(held) > ALLOWED_ENTRIES:
                held.popitem(last=False)

    def _items(self, token, key, photos, pool):
        albums = list(pool.map(lambda photo: self._album(token, key, photo["id"]), photos))
        self._allow(key, [(photo["id"], photo["path"]) for photo in photos])

        return [{
            "id": photo["id"],
            "title": album_name or photo["takenAt"][:4] or photo["title"],
            "takenAt": photo["takenAt"],
            "ratio": photo["ratio"],
            "image": IMAGE_ROUTE + photo["id"],
            "path": f"/photos/gallery/{album_id}/{photo['id']}" if album_id else "/photos/gallery",
        } for photo, (album_id, album_name) in zip(photos, albums)]

    def _on_this_day(self, token, key, today, pool):
        with self._lock:
            hit = self._days.get(key)

        if hit and hit[1] == today and self._clock() - hit[0] < DAY_SECONDS:
            return hit[2]

        replies = pool.map(
            lambda day: self._web.search(token, f"date:{day.isoformat()} type:image"), days_back(today))
        photos = [photo for reply in replies for photo in photos_from(reply["photos"])]

        with self._lock:
            self._days[key] = (self._clock(), today, photos[:ON_DAY_SHOWN])

        return photos[:ON_DAY_SHOWN]

    def _read(self, token, key, today):
        with ThreadPoolExecutor(max_workers=WORKERS) as pool:
            newest = photos_from(self._web.search(token, "type:image", newest=True)["photos"])[:ADDED_SHOWN]
            on_day = self._on_this_day(token, key, today, pool)

            return {
                "ok": True, "available": True, "day": today.isoformat(),
                "items": self._items(token, key, on_day, pool),
                "added": self._items(token, key, newest, pool),
            }

    def _note(self, reason):
        # Log only transitions, never details.
        if reason != self._last_reason:
            self._last_reason = reason

            if reason:
                LOGGER.warning("Photo Album card unavailable: %s", reason)

    def _list_items(self, token, key, name):
        """One extra category; its pictures may be fetched from now on."""
        if name == "albums":
            albums, pictures = album_entries(self._web.albums(token), ALBUMS_SHOWN)
            self._allow(key, pictures)

            return albums

        photos = photos_from(self._web.highlighted(token))[:HIGHLIGHTED_SHOWN]

        with ThreadPoolExecutor(max_workers=WORKERS) as pool:
            return self._items(token, key, photos, pool)

    def card(self, email, lists=()):
        token = self.account_for(email)
        payload = self._card(email)

        if not token or not lists or not payload.get("available"):
            return payload

        key = self._key(token)

        return {**payload, "more": {
            name: self._lists_held.get(key, name, lambda name=name: self._list_items(token, key, name))
            for name in lists}}

    def _card(self, email):
        token = self.account_for(email)

        if not token:
            return {"ok": True, "available": False}

        key = self._key(token)

        with self._lock:
            fetching = self._fetching.setdefault(key, Lock())

        # One read of Photos at a time per person; the others wait for its answer.
        with fetching:
            today = self._today()

            with self._lock:
                hit = self._cards.get(key)

            if hit and hit[2] == today and self._clock() - hit[0] < CACHE_SECONDS:
                return hit[1]

            try:
                payload = self._read(token, key, today)
                self._note("")
            except Unavailable as problem:
                self._note(problem.reason)
                payload = (hit[1] if hit and hit[2] == today and hit[1].get("available")
                           else {"ok": True, "available": False, "reason": "unavailable"})

            # Failures are cached too, so a refused token is not retried on every poll.
            with self._lock:
                if key not in self._cards and len(self._cards) >= MAX_CACHE_ENTRIES:
                    self._cards.pop(next(iter(self._cards)))

                self._cards[key] = (self._clock(), payload, today)

            return payload

    def bootstrap(self, email):
        """The card for the Home HTML, from the cache only; never waits on Photos."""
        token = self.account_for(email)

        if not token:
            return {"ready": True, "available": False}

        key = self._key(token)
        today = self._today()

        with self._lock:
            hit = self._cards.get(key)
            current = bool(hit) and hit[2] == today

            if key not in self._warming and not (current and self._clock() - hit[0] < CACHE_SECONDS):
                self._warming.add(key)
                Thread(target=self._warm, args=(email, key), name="photos-warm", daemon=True).start()

        if current and self._clock() - hit[0] < STALE_SECONDS:
            return {"ready": True, **hit[1]}

        return {"ready": False}

    def _warm(self, email, key):
        try:
            self.card(email)
        except Exception:
            LOGGER.exception("Photo Album warm-up failed")
        finally:
            with self._lock:
                self._warming.discard(key)

    def search(self, email, query):
        """Albums, then photos, matching what was typed. Nothing typed is kept or logged."""
        token = self.account_for(email)

        if not token:
            return {"ok": True, "available": False}

        # Quotes and colons are Lychee's search syntax, not part of a name.
        text = _text(re.sub(r'[":]', " ", str(query or "")), QUERY_MAX)

        if not text:
            return {"ok": True, "available": True, "items": []}

        key = self._key(token)

        with self._lock:
            searching = self._searching.setdefault(key, Lock())

        # One search at a time per person, so they cannot fill the request threads.
        with searching:
            try:
                reply = self._web.search(token, text, newest=True)
                albums, pictures = album_entries(reply.get("albums"), SEARCH_ALBUMS)
                self._allow(key, pictures)

                with ThreadPoolExecutor(max_workers=WORKERS) as pool:
                    found = self._items(token, key, photos_from(reply["photos"])[:SEARCH_PHOTOS], pool)
            except Unavailable:
                return {"ok": True, "available": False, "reason": "unavailable"}

        return {"ok": True, "available": True, "items": albums + found}

    def image(self, email, item_id):
        """(bytes, content type) for a picture this person has been shown, or None."""
        token = self.account_for(email)

        if not token or not _ID.fullmatch(str(item_id)):
            return None

        key = self._key(token)

        with self._lock:
            known = item_id in self._paths.get(key, {})

        # After a restart the page may still hold the old card; read it again once.
        if not known:
            self.card(email)

        with self._lock:
            path = self._paths.get(key, {}).get(item_id)
            cached = self._images.get((key, item_id))
            missed = self._misses.get((key, item_id))

        if not path:
            return None

        if cached:
            return cached

        if missed is not None and self._clock() - missed < MISS_SECONDS:
            return None

        found = None
        answered = True

        try:
            content_type, body = self._web.image(path)

            if content_type in IMAGE_TYPES and body:
                found = (body, content_type)
        except Unavailable as problem:
            answered = problem.reason.startswith("http_")

        with self._lock:
            if found:
                self._images[(key, item_id)] = found

                while len(self._images) > IMAGE_CACHE_ENTRIES:
                    self._images.popitem(last=False)
            elif answered:
                self._misses[(key, item_id)] = self._clock()

                while len(self._misses) > MAX_CACHE_ENTRIES:
                    self._misses.pop(next(iter(self._misses)))

        return found


def register_photos_shelf_routes(app, context=None):
    context = context or {}
    security = context.get("security")
    base_url = normalize_base_url(os.environ.get(URL_ENVIRONMENT, ""))

    if os.environ.get(URL_ENVIRONMENT, "").strip() and not base_url:
        LOGGER.warning("%s is not a plain http(s) address; the Photo Album card is off", URL_ENVIRONMENT)

    shelf = context.get("shelf") or PhotosShelf(base_url)
    app.config["KOTIBOT_PHOTOS_SHELF"] = shelf

    def current_email():
        return security.dashboard_session_email() if security else ""

    @app.route("/api/shelves/photos/card", methods=["GET"])
    def api_photos_card():
        response = jsonify(shelf.card(current_email(), wanted_lists(request.args.get("lists"), EXTRA_LISTS)))
        response.headers["Cache-Control"] = "no-store"

        return response

    @app.route("/api/shelves/photos/search", methods=["GET"])
    def api_photos_search():
        response = jsonify(shelf.search(current_email(), request.args.get("q", "")))
        response.headers["Cache-Control"] = "no-store"

        return response

    @app.route(IMAGE_ROUTE + "<item_id>", methods=["GET"])
    def api_photos_image(item_id):
        found = shelf.image(current_email(), item_id)

        if found is None:
            return jsonify({"ok": False, "error": "not_found"}), 404

        response = Response(found[0], mimetype=found[1])
        response.headers["Cache-Control"] = "private, max-age=300"

        return response

    app.extensions["kotibot_photos_bootstrap"] = lambda: shelf.bootstrap(current_email())
