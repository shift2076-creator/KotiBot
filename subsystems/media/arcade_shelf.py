"""RetroAssembly "Arcade" card for the dashboard Home page: the game this person played last.

Each KotiBot user sees only their own history. KotiBot holds one RetroAssembly
sign-in per KotiBot user (a protected credential, never in the browser, the repo
or the log), signs in as that person and reads their own play history, so
RetroAssembly decides what each may see. A user with no sign-in gets no card;
there is no shared fallback.

RetroAssembly has no published API. This uses the routes its own web app calls
(``/api/v1/auth/login``, ``/api/v1/launch_records``, ``/api/v1/files``), taken from
its source at the version pinned in the compose file; re-check them when it is upgraded.

The card is off unless ``KOTIBOT_ARCADE_URL`` is set. Every failure yields an
"unavailable" answer; no failure detail, URL or credential reaches the browser
or the log.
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

from flask import Response, jsonify

from server_core.credentials import CredentialMissingError, read_text_credential
from subsystems.media.calibre_shelf import Unavailable, parse_accounts
from subsystems.media.jellyfin_shelf import normalize_base_url


LOGGER = logging.getLogger(__name__)

URL_ENVIRONMENT = "KOTIBOT_ARCADE_URL"
ACCOUNTS_CREDENTIAL = "arcade-accounts"

CACHE_SECONDS = 30
STALE_SECONDS = 6 * 60 * 60
TIMEOUT_SECONDS = 6
MAX_BYTES = 1024 * 1024
MAX_COVER_BYTES = 2 * 1024 * 1024
MAX_CACHE_ENTRIES = 64
COVER_CACHE_ENTRIES = 24
TITLE_MAX = 120

COVER_ROUTE = "/api/shelves/arcade/cover/"

IMAGE_TYPES = frozenset({"image/jpeg", "image/png", "image/webp"})

_SPACE = re.compile(r"\s+")
_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")
# A stored file id is a relative path such as "roms/nes/<digest>.png".
_FILE_ID = re.compile(r"[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+){0,5}")
_PLATFORM = re.compile(r"[a-z0-9_-]{1,40}")

# Names for the consoles a home library is likely to hold; any other shows its RetroAssembly id.
PLATFORM_NAMES = {
    "arcade": "Arcade", "atari2600": "Atari 2600", "atari5200": "Atari 5200", "atari7800": "Atari 7800",
    "colecovision": "ColecoVision", "gb": "Game Boy", "gbc": "Game Boy Color", "gba": "Game Boy Advance",
    "gamegear": "Game Gear", "genesis": "Genesis", "mastersystem": "Master System", "n64": "Nintendo 64",
    "nds": "Nintendo DS", "neogeo": "Neo Geo", "nes": "NES", "psx": "PlayStation", "snes": "SNES",
    "tg16": "TurboGrafx-16", "vb": "Virtual Boy", "wonderswan": "WonderSwan",
}


class _NoRedirect(urlrequest.HTTPRedirectHandler):
    """Never follow a redirect, so a sign-in cannot be sent elsewhere."""

    def redirect_request(self, *args, **kwargs):
        return None


def _text(value, limit):
    return _SPACE.sub(" ", str(value or "")).strip()[:limit]


def _read_accounts():
    return parse_accounts(read_text_credential(ACCOUNTS_CREDENTIAL))


def _played_at(value):
    """ISO time for a launch time that arrives as an ISO date string (RetroAssembly's aggregate) or milliseconds."""
    try:
        if isinstance(value, str) and not re.fullmatch(r"\d{10,16}", value.strip()):
            moment = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))

            if moment.tzinfo is None:
                moment = moment.replace(tzinfo=timezone.utc)
        elif isinstance(value, (int, float, str)) and not isinstance(value, bool):
            moment = datetime.fromtimestamp(float(value) / 1000, timezone.utc)
        else:
            return ""
    except (TypeError, ValueError, OverflowError, OSError):
        return ""

    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _boxart(rom):
    """The first stored box-art file id, or ''."""
    first = str(rom.get("gameBoxartFileIds") or "").split(",")[0].strip()

    return first if _FILE_ID.fullmatch(first) and ".." not in first else ""


def map_game(rom):
    """Reduce one launch record to (what the card shows, box-art file id); (None, "") when unusable."""
    if not isinstance(rom, dict):
        return None, ""

    rom_id = str(rom.get("id") or "")
    platform = str(rom.get("platform") or "")
    file_name = str(rom.get("fileName") or "")

    if not _ID.fullmatch(rom_id) or not _PLATFORM.fullmatch(platform) or not file_name or "/" in file_name:
        return None, ""

    title = _text(rom.get("gameName") or os.path.splitext(file_name)[0], TITLE_MAX)

    if not title:
        return None, ""

    art = _boxart(rom)

    return {
        "id": rom_id,
        "title": title,
        "platform": PLATFORM_NAMES.get(platform, platform),
        "playedAt": _played_at(rom.get("lastLaunched")),
        "cover": f"{COVER_ROUTE}{rom_id}" if art else "",
        # RetroAssembly's own page for the game; the browser adds the Arcade address.
        "path": f"/library/platform/{urlparse.quote(platform, safe='')}/rom/{urlparse.quote(file_name, safe='')}",
    }, art


class RetroAssembly:
    """The HTTP calls. Nothing is kept between calls."""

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

    def sign_in(self, account):
        """The session token for this person."""
        data = urlparse.urlencode({"username": account[0], "password": account[1]}).encode()
        status, headers, _ = self._send(
            "/api/v1/auth/login",
            headers={"Content-Type": "application/x-www-form-urlencoded"}, data=data)

        if status != 200:
            raise Unavailable("sign_in")

        for line in headers.get_all("Set-Cookie") or []:
            name, _, value = line.split(";")[0].partition("=")

            if name.strip() == "token" and value.strip():
                return value.strip()

        raise Unavailable("sign_in")

    def get(self, token, path, max_bytes=MAX_BYTES):
        """GET as the signed-in person. Returns (content type, body); 401 and 400 mean the session ended."""
        status, headers, body = self._send(path, headers={"Cookie": f"token={token}"}, max_bytes=max_bytes)

        if status in (400, 401, 403):
            raise Unavailable("session")

        if status != 200:
            raise Unavailable(f"http_{status}")

        return str(headers.get("Content-Type") or "").split(";")[0].strip().lower(), body


class ArcadeShelf:
    def __init__(self, base_url, *, accounts=None, web=None, clock=time.monotonic):
        self.base_url = base_url
        self._accounts = accounts or _read_accounts
        self._web = web or RetroAssembly(base_url)
        self._clock = clock
        self._lock = Lock()
        self._cards = {}
        self._art = {}
        self._tokens = {}
        self._covers = OrderedDict()
        self._fetching = {}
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

    def _call(self, account, path, max_bytes=MAX_BYTES):
        """GET as this person, signing in first or again when the session is missing or has ended."""
        key = self._key(account)

        for attempt in (0, 1):
            with self._lock:
                token = self._tokens.get(key)

            if not token:
                token = self._web.sign_in(account)

                with self._lock:
                    self._tokens[key] = token

            try:
                return self._web.get(token, path, max_bytes)
            except Unavailable as problem:
                with self._lock:
                    self._tokens.pop(key, None)

                if problem.reason != "session" or attempt:
                    raise

        raise Unavailable("session")

    def _fresh(self, account):
        body = self._call(account, "/api/v1/launch_records?page=1&page_size=1")[1]

        try:
            roms = json.loads(body).get("roms")
        except (ValueError, AttributeError):
            raise Unavailable("bad_reply") from None

        if not isinstance(roms, list):
            raise Unavailable("bad_reply")

        game, art = map_game(roms[0]) if roms else (None, "")

        return {"ok": True, "available": True, "game": game}, art

    def _note(self, reason):
        # Log only transitions, never details.
        if reason != self._last_reason:
            self._last_reason = reason

            if reason:
                LOGGER.warning("Arcade card unavailable: %s", reason)

    def card(self, email):
        account = self.account_for(email)

        if not account:
            return {"ok": True, "available": False}

        key = self._key(account)

        with self._lock:
            fetching = self._fetching.setdefault(key, Lock())

        # One read of RetroAssembly at a time per person; the others wait for its answer.
        with fetching:
            with self._lock:
                hit = self._cards.get(key)

            if hit and self._clock() - hit[0] < CACHE_SECONDS:
                return hit[1]

            try:
                payload, art = self._fresh(account)
                self._note("")

                with self._lock:
                    self._art[key] = (payload["game"]["id"], art) if payload["game"] and art else None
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
        """The card for the Home HTML, from the cache only; never waits on RetroAssembly."""
        account = self.account_for(email)

        if not account:
            return {"ready": True, "available": False}

        key = self._key(account)

        with self._lock:
            hit = self._cards.get(key)

            if key not in self._warming and (not hit or self._clock() - hit[0] >= CACHE_SECONDS):
                self._warming.add(key)
                Thread(target=self._warm, args=(email, key), name="arcade-warm", daemon=True).start()

        if hit and self._clock() - hit[0] < STALE_SECONDS:
            return {"ready": True, **hit[1]}

        return {"ready": False}

    def _warm(self, email, key):
        try:
            self.card(email)
        except Exception:
            LOGGER.exception("Arcade warm-up failed")
        finally:
            with self._lock:
                self._warming.discard(key)

    def cover(self, email, rom_id):
        """(bytes, content type) for the box art of the game on this person's card, or None."""
        account = self.account_for(email)

        if not account or not _ID.fullmatch(str(rom_id)):
            return None

        key = self._key(account)

        with self._lock:
            hit = self._cards.get(key)

        # Checked against the card already held, however old: reading RetroAssembly again for
        # each cover would tie up the server's request threads.
        if not (hit and self._clock() - hit[0] < STALE_SECONDS):
            self.card(email)

        with self._lock:
            held = self._art.get(key)

        if not held or held[0] != rom_id:
            return None

        cached_key = (key, held[1])

        with self._lock:
            cached = self._covers.get(cached_key)

        if cached:
            return cached

        try:
            content_type, body = self._call(
                account, "/api/v1/files/" + urlparse.quote(held[1], safe=""), MAX_COVER_BYTES)
        except Unavailable:
            return None

        if content_type not in IMAGE_TYPES or not body:
            return None

        with self._lock:
            self._covers[cached_key] = (body, content_type)

            while len(self._covers) > COVER_CACHE_ENTRIES:
                self._covers.popitem(last=False)

        return body, content_type


def register_arcade_shelf_routes(app, context=None):
    context = context or {}
    security = context.get("security")
    base_url = normalize_base_url(os.environ.get(URL_ENVIRONMENT, ""))

    if os.environ.get(URL_ENVIRONMENT, "").strip() and not base_url:
        LOGGER.warning("%s is not a plain http(s) address; the Arcade card is off", URL_ENVIRONMENT)

    shelf = context.get("shelf") or ArcadeShelf(base_url)
    app.config["KOTIBOT_ARCADE_SHELF"] = shelf

    def current_email():
        return security.dashboard_session_email() if security else ""

    @app.route("/api/shelves/arcade/card", methods=["GET"])
    def api_arcade_card():
        response = jsonify(shelf.card(current_email()))
        response.headers["Cache-Control"] = "no-store"

        return response

    @app.route(COVER_ROUTE + "<rom_id>", methods=["GET"])
    def api_arcade_cover(rom_id):
        found = shelf.cover(current_email(), rom_id)

        if found is None:
            return jsonify({"ok": False, "error": "not_found"}), 404

        response = Response(found[0], mimetype=found[1])
        response.headers["Cache-Control"] = "private, max-age=300"

        return response

    app.extensions["kotibot_arcade_bootstrap"] = lambda: shelf.bootstrap(current_email())
