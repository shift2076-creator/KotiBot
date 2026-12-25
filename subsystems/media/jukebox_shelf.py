"""Navidrome "Jukebox" card for the dashboard Home page: what this person played lately.

Each KotiBot user sees only their own history. KotiBot holds one Navidrome sign-in per
KotiBot user (a protected credential, never in the browser, the repo or the log), signs
in as that person and reads their own play dates, so Navidrome decides what each may see.
A user with no sign-in gets no card; there is no shared fallback.

The card shows the last few things played, newest first, then the newest albums in the
library. When the songs played most
recently came from one album, in a row, the card shows that album once instead of its
songs; a song that stands alone is shown as the song (with its album's cover).

Navidrome's own web app calls ``/auth/login`` and ``/api/song``; the cover comes from the
Subsonic ``getCoverArt`` call, signed with the salt and token the sign-in returns (the
password is never sent twice). Re-check these when Navidrome is upgraded.

The card is off unless ``KOTIBOT_JUKEBOX_URL`` is set (``KOTIBOT_JUKEBOX_PATH`` is
Navidrome's base path, ``/music`` by default). Every failure yields an "unavailable"
answer; no failure detail, URL or credential reaches the browser or the log.
"""

from __future__ import annotations

from collections import OrderedDict
from datetime import datetime, timezone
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
from subsystems.media.arcade_shelf import _NoRedirect, _text, watermark_seed
from subsystems.media.calibre_shelf import Unavailable, parse_accounts
from subsystems.media.jellyfin_shelf import normalize_base_url
from subsystems.media.shelf_lists import ShelfLists, wanted_lists


LOGGER = logging.getLogger(__name__)

URL_ENVIRONMENT = "KOTIBOT_JUKEBOX_URL"
PATH_ENVIRONMENT = "KOTIBOT_JUKEBOX_PATH"
DEFAULT_PATH = "/music"
ACCOUNTS_CREDENTIAL = "jukebox-accounts"

CACHE_SECONDS = 30
STALE_SECONDS = 6 * 60 * 60
TIMEOUT_SECONDS = 6
MAX_BYTES = 2 * 1024 * 1024
MAX_COVER_BYTES = 2 * 1024 * 1024
MAX_CACHE_ENTRIES = 64
COVER_CACHE_ENTRIES = 96
MISS_SECONDS = 5 * 60
TITLE_MAX = 120

# How many entries the card shows, and how many songs in a row from one album make it an album.
# Enough for five rows of covers on a wide card.
SHOWN = 40
SEARCH_ALBUMS = 16
SEARCH_SONGS = 8
QUERY_MAX = 80
FOUND_ENTRIES = 240
ALBUM_RUN = 2
# How many recently played songs are read to find them.
READ_SONGS = 240

IMAGE_TYPES = frozenset({"image/jpeg", "image/png", "image/webp"})
COVER_ROUTE = "/api/shelves/jukebox/cover/"

# Navidrome ids are letters, digits, dashes and underscores (22 characters in practice).
_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")
# List filter that leaves out deleted files. The value must be a string; a JSON boolean makes Navidrome answer 500.
PRESENT = json.dumps({"missing": "false"})
SUBSONIC_VERSION = "1.16.1"
CLIENT_NAME = "KotiBot"
# The card's extra categories; all but the playlists are Subsonic album lists, by these names.
ALBUM_LISTS = {"fav": "starred", "most": "frequent", "top": "highest", "random": "random"}
EXTRA_LISTS = (*ALBUM_LISTS, "playlists")
# A new random pick at every refresh would change the covers under the person's finger.
RANDOM_SECONDS = 600


def _read_accounts():
    return parse_accounts(app_sign_ins.read(ACCOUNTS_CREDENTIAL))


def _played_at(value):
    """ISO time (UTC, seconds) for a play date, or '' for none (Navidrome writes year 1 for never)."""
    try:
        moment = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))

        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return ""

    if moment.year < 2000:
        return ""

    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _entry(song):
    """One song as (id, title, artist, album id, album, played at), or None when it is unusable, gone or never played."""
    # Navidrome keeps a deleted file's row, with its plays, and marks it missing.
    if not isinstance(song, dict) or song.get("missing"):
        return None

    song_id = str(song.get("id") or "")
    title = _text(song.get("title"), TITLE_MAX)
    played = _played_at(song.get("playDate"))

    if not _ID.fullmatch(song_id) or not title or not played:
        return None

    album_id = str(song.get("albumId") or "")

    return {
        "id": song_id,
        "title": title,
        "artist": _text(song.get("artist") or song.get("albumArtist"), TITLE_MAX),
        "albumArtist": _text(song.get("albumArtist") or song.get("artist"), TITLE_MAX),
        "albumId": album_id if _ID.fullmatch(album_id) else "",
        "album": _text(song.get("album"), TITLE_MAX),
        "playedAt": played,
    }


def _link(album_id):
    """Navidrome's own page for the album; the browser adds the Jukebox address."""
    return f"/music/app/#/album/{album_id}/show" if album_id else "/music/"


def recent_items(songs, shown=SHOWN, run=ALBUM_RUN):
    """The card's entries, newest first, from songs sorted newest first.

    ``run`` songs or more in a row from one album become that album; anything else is a song.
    """
    entries = [entry for entry in map(_entry, songs if isinstance(songs, list) else []) if entry]
    items = []
    seen = set()
    index = 0

    while index < len(entries) and len(items) < shown:
        first = entries[index]
        length = 1

        while (first["albumId"] and index + length < len(entries)
               and entries[index + length]["albumId"] == first["albumId"]):
            length += 1

        if first["albumId"] and length >= run:
            key = ("album", first["albumId"])
            item = {
                "kind": "album", "id": first["albumId"], "title": first["album"] or first["title"],
                "subtitle": first["albumArtist"], "albumId": first["albumId"],
                "playedAt": first["playedAt"], "path": _link(first["albumId"]),
            }
            index += length
        else:
            key = ("song", first["id"])
            item = {
                "kind": "song", "id": first["id"], "title": first["title"],
                "subtitle": " · ".join(part for part in (first["artist"], first["album"]) if part),
                "albumId": first["albumId"], "playedAt": first["playedAt"], "path": _link(first["albumId"]),
            }
            index += 1

        if key in seen:
            continue

        seen.add(key)
        item["cover"] = f"{COVER_ROUTE}{item['albumId']}" if item["albumId"] else ""
        items.append(item)

    return items


def added_items(albums, shown=SHOWN):
    """The newest albums, in the order Navidrome lists them."""
    items = []

    for album in albums if isinstance(albums, list) else []:
        if not isinstance(album, dict) or album.get("missing"):
            continue

        album_id = str(album.get("id") or "")
        title = _text(album.get("name"), TITLE_MAX)

        if _ID.fullmatch(album_id) and title:
            items.append({
                "kind": "album", "id": album_id, "title": title,
                "subtitle": _text(album.get("albumArtist") or album.get("artist"), TITLE_MAX),
                "albumId": album_id, "path": _link(album_id), "cover": f"{COVER_ROUTE}{album_id}",
            })

    return items[:shown]


def playlist_items(playlists, shown=SHOWN):
    """This person's and the shared playlists, in the order Navidrome lists them."""
    items = []

    for playlist in playlists if isinstance(playlists, list) else []:
        playlist = playlist if isinstance(playlist, dict) else {}
        playlist_id = str(playlist.get("id") or "")
        title = _text(playlist.get("name"), TITLE_MAX)

        if _ID.fullmatch(playlist_id) and _ID.fullmatch(f"pl-{playlist_id}") and title:
            count = playlist.get("songCount")
            items.append({
                "kind": "playlist", "id": playlist_id, "title": title,
                "subtitle": f"{count} songs" if type(count) is int else "",
                "albumId": f"pl-{playlist_id}", "path": f"/music/app/#/playlist/{playlist_id}/show",
                "cover": f"{COVER_ROUTE}pl-{playlist_id}",
            })

    return items[:shown]


def found_items(result, limit=SEARCH_ALBUMS + SEARCH_SONGS):
    """Albums then songs from a Subsonic search, each opening its album."""
    result = result if isinstance(result, dict) else {}
    albums = added_items(result.get("album"), limit)
    songs = []

    for song in result.get("song") if isinstance(result.get("song"), list) else []:
        song = song if isinstance(song, dict) else {}
        album_id = str(song.get("albumId") or "")
        song_id = str(song.get("id") or "")
        title = _text(song.get("title"), TITLE_MAX)

        if _ID.fullmatch(album_id) and _ID.fullmatch(song_id) and title:
            songs.append({
                "kind": "song", "id": song_id, "title": title,
                "subtitle": _text(song.get("artist"), TITLE_MAX),
                "albumId": album_id, "path": _link(album_id), "cover": f"{COVER_ROUTE}{album_id}",
            })

    return (albums + songs)[:limit]


def base_path():
    """The path Navidrome is served under; every call to it starts with this."""
    path = "/" + (os.environ.get(PATH_ENVIRONMENT) or DEFAULT_PATH).strip().strip("/")
    return path if re.fullmatch(r"(/[A-Za-z0-9_.-]+)*", path) else DEFAULT_PATH


class Navidrome:
    """The HTTP calls. Nothing is kept between calls."""

    def __init__(self, base_url, path=DEFAULT_PATH, opener=None):
        self.base_url = base_url + path.rstrip("/")
        self._opener = opener or urlrequest.build_opener(_NoRedirect)

    def _send(self, path, *, headers=None, data=None, max_bytes=MAX_BYTES):
        request = urlrequest.Request(self.base_url + path, data=data, headers=headers or {},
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

    def sign_in(self, account):
        """The session: the API token, and the salt and token that sign Subsonic calls."""
        status, _, body = self._send(
            "/auth/login", headers={"Content-Type": "application/json"},
            data=json.dumps({"username": account[0], "password": account[1]}).encode())

        if status != 200:
            raise Unavailable("sign_in")

        try:
            reply = json.loads(body)
            session = {
                "token": str(reply["token"]), "user": str(reply.get("username") or account[0]),
                "salt": str(reply["subsonicSalt"]), "sonic": str(reply["subsonicToken"]),
            }
        except (ValueError, KeyError, TypeError):
            raise Unavailable("sign_in") from None

        if not session["token"]:
            raise Unavailable("sign_in")

        return session

    def _list(self, session, kind, count, sort):
        """One of Navidrome's own lists, newest first (raw), without deleted files."""
        query = urlparse.urlencode({
            "_start": 0, "_end": count, "_sort": sort, "_order": "DESC", "_filters": PRESENT})
        status, _, body = self._send(
            f"/api/{kind}?{query}", headers={"x-nd-authorization": f"Bearer {session['token']}"})

        if status in (401, 403):
            raise Unavailable("session")

        if status != 200:
            raise Unavailable(f"http_{status}")

        try:
            reply = json.loads(body)
        except ValueError:
            raise Unavailable("bad_reply") from None

        if not isinstance(reply, list):
            raise Unavailable("bad_reply")

        return reply

    def songs(self, session):
        """The songs played most recently by this person."""
        return self._list(session, "song", READ_SONGS, "playDate")

    def albums(self, session):
        """The albums added to the library most recently."""
        return self._list(session, "album", SHOWN, "recently_added")

    @staticmethod
    def _signed(session):
        """What every Subsonic call carries."""
        return {"u": session["user"], "t": session["sonic"], "s": session["salt"],
                "v": SUBSONIC_VERSION, "c": CLIENT_NAME}

    def search(self, session, text):
        """Albums and songs matching what was typed (Subsonic search3)."""
        query = urlparse.urlencode({
            "query": text, "albumCount": SEARCH_ALBUMS, "songCount": SEARCH_SONGS, "artistCount": 0,
            "f": "json", **self._signed(session)})
        status, _, body = self._send(f"/rest/search3?{query}")

        if status != 200:
            raise Unavailable(f"http_{status}")

        try:
            reply = json.loads(body)["subsonic-response"]

            if reply.get("status") != "ok":
                raise Unavailable("session")

            return reply.get("searchResult3") or {}
        except (ValueError, KeyError, TypeError, AttributeError):
            raise Unavailable("bad_reply") from None

    def _subsonic(self, session, call, **params):
        """The body of one Subsonic answer."""
        query = urlparse.urlencode({**params, "f": "json", **self._signed(session)})
        status, _, body = self._send(f"/rest/{call}?{query}")

        if status != 200:
            raise Unavailable(f"http_{status}")

        try:
            reply = json.loads(body)["subsonic-response"]

            if reply.get("status") != "ok":
                raise Unavailable("session")

            return reply
        except (ValueError, KeyError, TypeError, AttributeError):
            raise Unavailable("bad_reply") from None

    def album_list(self, session, kind):
        """One of Subsonic's album lists: starred, frequent, highest or random."""
        reply = self._subsonic(session, "getAlbumList2", type=kind, size=SHOWN)

        return (reply.get("albumList2") or {}).get("album") or []

    def playlists(self, session):
        return (self._subsonic(session, "getPlaylists").get("playlists") or {}).get("playlist") or []

    def cover(self, session, album_id):
        """(content type, bytes) of an album's or a playlist's cover."""
        art = album_id if album_id.startswith("pl-") else f"al-{album_id}"
        query = urlparse.urlencode({"id": art, "size": 400, **self._signed(session)})
        status, headers, body = self._send(f"/rest/getCoverArt?{query}", max_bytes=MAX_COVER_BYTES)

        if status != 200:
            raise Unavailable(f"http_{status}")

        return str(headers.get("Content-Type") or "").split(";")[0].strip().lower(), body


class JukeboxShelf:
    def __init__(self, base_url, *, path=DEFAULT_PATH, accounts=None, web=None, clock=time.monotonic):
        self.base_url = base_url
        self._accounts = accounts or _read_accounts
        self._web = web or Navidrome(base_url, path)
        self._clock = clock
        self._lock = Lock()
        self._cards = {}
        self._albums = {}
        self._sessions = {}
        self._covers = OrderedDict()
        self._misses = {}
        self._fetching = {}
        self._warming = set()
        self._last_reason = ""
        self._found = {}
        self._searching = {}
        self._listed = {}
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
    def _key(account):
        return hashlib.sha256("\0".join(account).encode()).hexdigest()

    def _session(self, account, key, fresh=False):
        with self._lock:
            session = None if fresh else self._sessions.get(key)

        if session:
            return session

        session = self._web.sign_in(account)

        with self._lock:
            self._sessions[key] = session

        return session

    def _lists(self, account, key):
        """The recent songs and newest albums, signing in first or again when the session is missing or has ended."""
        for attempt in (0, 1):
            session = self._session(account, key, fresh=bool(attempt))

            try:
                return self._web.songs(session), self._web.albums(session)
            except Unavailable as problem:
                with self._lock:
                    self._sessions.pop(key, None)

                if problem.reason != "session" or attempt:
                    raise

        raise Unavailable("session")

    def _note(self, reason):
        # Log only transitions, never details.
        if reason != self._last_reason:
            self._last_reason = reason

            if reason:
                LOGGER.warning("Jukebox card unavailable: %s", reason)

    def _list_items(self, account, key, name):
        """One extra category, signing in again when the session has ended."""
        for attempt in (0, 1):
            session = self._session(account, key, fresh=bool(attempt))

            try:
                if name == "playlists":
                    items = playlist_items(self._web.playlists(session))
                else:
                    items = added_items(self._web.album_list(session, ALBUM_LISTS[name]))

                break
            except Unavailable as problem:
                with self._lock:
                    self._sessions.pop(key, None)

                if problem.reason != "session" or attempt:
                    raise

        # Their covers may be fetched from now on.
        with self._lock:
            seen = self._listed.setdefault(key, OrderedDict())

            for item in items:
                seen.pop(item["albumId"], None)
                seen[item["albumId"]] = True

            while len(seen) > FOUND_ENTRIES:
                seen.popitem(last=False)

        return items

    def card(self, email, lists=()):
        account = self.account_for(email)
        payload = self._card(email)

        if not account or not lists or not payload.get("available"):
            return payload

        key = self._key(account)

        return {**payload, "more": {
            name: self._lists_held.get(key, name, lambda name=name: self._list_items(account, key, name),
                                       RANDOM_SECONDS if name == "random" else None)
            for name in lists}}

    def _card(self, email):
        account = self.account_for(email)

        if not account:
            return {"ok": True, "available": False}

        key = self._key(account)

        with self._lock:
            fetching = self._fetching.setdefault(key, Lock())

        # One read of Navidrome at a time per person; the others wait for its answer.
        with fetching:
            with self._lock:
                hit = self._cards.get(key)

            if hit and self._clock() - hit[0] < CACHE_SECONDS:
                return hit[1]

            try:
                songs, albums = self._lists(account, key)
                items, added = recent_items(songs), added_items(albums)
                payload = {"ok": True, "available": True, "items": items, "added": added,
                           "seed": watermark_seed(account[0])}
                self._note("")

                with self._lock:
                    self._albums[key] = {item["albumId"] for item in items + added if item["albumId"]}
            except Unavailable as problem:
                self._note(problem.reason)
                payload = (hit[1] if hit and hit[1].get("available")
                           else {"ok": True, "available": False, "reason": "unavailable"})

            # Failures are cached too, so a wrong password is not retried on every poll.
            with self._lock:
                if key not in self._cards and len(self._cards) >= MAX_CACHE_ENTRIES:
                    self._cards.pop(next(iter(self._cards)))

                self._cards[key] = (self._clock(), payload)

            return payload

    def bootstrap(self, email):
        """The card for the Home HTML, from the cache only; never waits on Navidrome."""
        account = self.account_for(email)

        if not account:
            return {"ready": True, "available": False}

        key = self._key(account)

        with self._lock:
            hit = self._cards.get(key)

            if key not in self._warming and (not hit or self._clock() - hit[0] >= CACHE_SECONDS):
                self._warming.add(key)
                Thread(target=self._warm, args=(email, key), name="jukebox-warm", daemon=True).start()

        if hit and self._clock() - hit[0] < STALE_SECONDS:
            return {"ready": True, **hit[1]}

        return {"ready": False}

    def _warm(self, email, key):
        try:
            self.card(email)
        except Exception:
            LOGGER.exception("Jukebox warm-up failed")
        finally:
            with self._lock:
                self._warming.discard(key)

    def search(self, email, query):
        """Albums and songs Navidrome finds for this person. Nothing typed is kept or logged."""
        account = self.account_for(email)

        if not account:
            return {"ok": True, "available": False}

        text = _text(query, QUERY_MAX)

        if not text:
            return {"ok": True, "available": True, "items": []}

        key = self._key(account)

        with self._lock:
            searching = self._searching.setdefault(key, Lock())

        # One search at a time per person, so they cannot fill the request threads.
        with searching:
            items = None

            for attempt in (0, 1):
                try:
                    items = found_items(self._web.search(self._session(account, key, fresh=bool(attempt)), text))
                    break
                except Unavailable as problem:
                    with self._lock:
                        self._sessions.pop(key, None)

                    if problem.reason != "session":
                        break

        if items is None:
            return {"ok": True, "available": False, "reason": "unavailable"}

        with self._lock:
            seen = self._found.setdefault(key, OrderedDict())

            for item in items:
                seen.pop(item["albumId"], None)
                seen[item["albumId"]] = True

            while len(seen) > FOUND_ENTRIES:
                seen.popitem(last=False)

        return {"ok": True, "available": True, "items": items}

    def cover(self, email, album_id):
        """(bytes, content type) for an album on this person's card or search results, or None."""
        account = self.account_for(email)

        if not account or not _ID.fullmatch(str(album_id)):
            return None

        key = self._key(account)

        with self._lock:
            hit = self._cards.get(key)

        # Checked against the card already held, however old, so covers do not each read Navidrome again.
        if not (hit and self._clock() - hit[0] < STALE_SECONDS):
            self.card(email)

        with self._lock:
            allowed = (self._albums.get(key, set()) | set(self._found.get(key, ()))
                       | set(self._listed.get(key, ())))
            cached = self._covers.get((key, album_id))
            missed = self._misses.get((key, album_id))

        if album_id not in allowed:
            return None

        if cached:
            return cached

        if missed is not None and self._clock() - missed < MISS_SECONDS:
            return None

        found = None
        answered = True

        try:
            content_type, body = self._web.cover(self._session(account, key), album_id)

            if content_type in IMAGE_TYPES and body:
                found = (body, content_type)
        except Unavailable as problem:
            answered = problem.reason.startswith("http_")

            with self._lock:
                self._sessions.pop(key, None)

        with self._lock:
            if found:
                self._covers[(key, album_id)] = found

                while len(self._covers) > COVER_CACHE_ENTRIES:
                    self._covers.popitem(last=False)
            elif answered:
                self._misses[(key, album_id)] = self._clock()

                while len(self._misses) > MAX_CACHE_ENTRIES:
                    self._misses.pop(next(iter(self._misses)))

        return found


def register_jukebox_shelf_routes(app, context=None):
    context = context or {}
    security = context.get("security")
    base_url = normalize_base_url(os.environ.get(URL_ENVIRONMENT, ""))
    path = base_path()

    if os.environ.get(URL_ENVIRONMENT, "").strip() and not base_url:
        LOGGER.warning("%s is not a plain http(s) address; the Jukebox card is off", URL_ENVIRONMENT)

    shelf = context.get("shelf") or JukeboxShelf(base_url, path=path)
    app.config["KOTIBOT_JUKEBOX_SHELF"] = shelf

    def current_email():
        return security.dashboard_session_email() if security else ""

    @app.route("/api/shelves/jukebox/card", methods=["GET"])
    def api_jukebox_card():
        response = jsonify(shelf.card(current_email(), wanted_lists(request.args.get("lists"), EXTRA_LISTS)))
        response.headers["Cache-Control"] = "no-store"

        return response

    @app.route("/api/shelves/jukebox/search", methods=["GET"])
    def api_jukebox_search():
        response = jsonify(shelf.search(current_email(), request.args.get("q", "")))
        response.headers["Cache-Control"] = "no-store"

        return response

    @app.route(COVER_ROUTE + "<album_id>", methods=["GET"])
    def api_jukebox_cover(album_id):
        found = shelf.cover(current_email(), album_id)

        if found is None:
            return jsonify({"ok": False, "error": "not_found"}), 404

        response = Response(found[0], mimetype=found[1])
        response.headers["Cache-Control"] = "private, max-age=300"

        return response

    app.extensions["kotibot_jukebox_bootstrap"] = lambda: shelf.bootstrap(current_email())
