"""RetroAssembly "Arcade" card for the dashboard Home page: the game this person played last.

Each KotiBot user sees only their own history. KotiBot holds one RetroAssembly
sign-in per KotiBot user (a protected credential, never in the browser, the repo
or the log), signs in as that person and reads their own play history, so
RetroAssembly decides what each may see. A user with no sign-in gets no card;
there is no shared fallback.

RetroAssembly has no published API. This uses the routes its own web app calls
(``/api/v1/auth/login``, ``/api/v1/launch_records``, ``/api/v1/files``), taken from
its source at the version pinned in the compose file; re-check them when it is upgraded.

Box art: RetroAssembly shows a game's own uploaded art, else the public Libretro
thumbnails its web app loads in the browser. The browser here never contacts another
site, so KotiBot fetches that same public image (only the game's name and console
leave the house) from a short list of hosts, and serves it from its own cache.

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
from threading import BoundedSemaphore, Lock, Thread
from urllib import error as urlerror
from urllib import parse as urlparse
from urllib import request as urlrequest

from flask import Response, jsonify, request

from server_core import app_sign_ins
from server_core.credentials import CredentialMissingError
from subsystems.media.calibre_shelf import Unavailable, parse_accounts, watermark_seed
from subsystems.media.jellyfin_shelf import normalize_base_url
from subsystems.media.shelf_lists import ShelfLists, wanted_lists


LOGGER = logging.getLogger(__name__)

URL_ENVIRONMENT = "KOTIBOT_ARCADE_URL"
ACCOUNTS_CREDENTIAL = "arcade-accounts"

# Games the card can page through, one to a page.
SHOWN = 12
# Enough for five rows of covers on a wide card.
ADDED_SHOWN = 40
SEARCH_LIMIT = 24
QUERY_MAX = 80
FOUND_ENTRIES = 240
CACHE_SECONDS = 30
STALE_SECONDS = 6 * 60 * 60
TIMEOUT_SECONDS = 6
MAX_BYTES = 1024 * 1024
MAX_COVER_BYTES = 2 * 1024 * 1024
MAX_CACHE_ENTRIES = 64
COVER_CACHE_ENTRIES = 64
# Covers waiting on an outside site at once; the rest get none this time, so the server keeps threads free.
OUTSIDE_WAITERS = 4
MAX_PAGE_DATA_BYTES = 4 * 1024 * 1024
# RetroAssembly's REST API has no list of games by date added. Its own "Games, newest first" page does, and this
# is that page's data (React Router "single fetch").
ADDED_PATH = "/library/roms.data?sort=added&direction=desc"
TITLE_MAX = 120
# Favorites have no REST list either; this is the data of RetroAssembly's own favorites page.
FAVORITES_PATH = "/library/favorites.data"
EXTRA_LISTS = ("fav",)

COVER_ROUTE = "/api/shelves/arcade/cover/"

IMAGE_TYPES = frozenset({"image/jpeg", "image/png", "image/webp"})

LIBRETRO_HOST = "https://thumbnails.libretro.com/"
IMAGE_HOSTS = frozenset({"thumbnails.libretro.com", "raw.githubusercontent.com", "api.github.com"})
GITHUB_TREE = "https://api.github.com/repos/libretro-thumbnails/%s/git/trees/master?recursive=1"
GITHUB_RAW = "https://raw.githubusercontent.com/libretro-thumbnails/%s/master/"
THUMBNAIL_TYPES = ("Named_Boxarts", "Named_Titles", "Named_Snaps")
IMAGE_TIMEOUT_SECONDS = 3
MAX_THUMBNAIL_URLS = 6
MISS_SECONDS = 60 * 60
MAX_LISTING_BYTES = 8 * 1024 * 1024
LISTING_CACHE_ENTRIES = 12
LISTING_SECONDS = 24 * 60 * 60

_SPACE = re.compile(r"\s+")
_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")
# A stored file id is a relative path such as "roms/nes/<digest>.png".
_FILE_ID = re.compile(r"[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+){0,5}")
_PLATFORM = re.compile(r"[a-z0-9_-]{1,40}")
_BAD_THUMBNAIL_CHARS = re.compile(r'[&*/:`<>?\\]|\|"')

# Names for the consoles a home library is likely to hold (RetroAssembly's own ids); any other shows its id.
PLATFORM_NAMES = {
    "arcade": "Arcade", "atari2600": "Atari 2600", "atari5200": "Atari 5200", "atari7800": "Atari 7800",
    "atarilynx": "Atari Lynx", "colecovision": "ColecoVision", "famicom": "Famicom", "fds": "Famicom Disk System",
    "gamegear": "Game Gear", "gb": "Game Boy", "gba": "Game Boy Advance", "gbc": "Game Boy Color",
    "genesis": "Genesis", "megadrive": "Mega Drive", "n64": "Nintendo 64", "nes": "NES", "ngp": "Neo Geo Pocket",
    "ngpc": "Neo Geo Pocket Color", "pcengine": "PC Engine", "psx": "PlayStation", "sega32x": "32X",
    "sfc": "Super Famicom", "sms": "Master System", "snes": "SNES", "vb": "Virtual Boy",
    "wonderswan": "WonderSwan", "wonderswancolor": "WonderSwan Color",
}

# The Libretro thumbnail folder for each console, as RetroAssembly names them. A console not listed has no art.
LIBRETRO_SYSTEMS = {
    "arcade": "MAME", "atari2600": "Atari - 2600", "atari5200": "Atari - 5200", "atari7800": "Atari - 7800",
    "atarilynx": "Atari - Lynx", "channelf": "Fairchild - Channel F", "colecovision": "Coleco - ColecoVision",
    "famicom": "Nintendo - Nintendo Entertainment System", "fds": "Nintendo - Family Computer Disk System",
    "gamegear": "Sega - Game Gear", "gb": "Nintendo - Game Boy", "gba": "Nintendo - Game Boy Advance",
    "gbc": "Nintendo - Game Boy Color", "genesis": "Sega - Mega Drive - Genesis",
    "megadrive": "Sega - Mega Drive - Genesis", "nes": "Nintendo - Nintendo Entertainment System",
    "ngp": "SNK - Neo Geo Pocket", "ngpc": "SNK - Neo Geo Pocket Color", "odyssey2": "Magnavox - Odyssey2",
    "pcengine": "NEC - PC Engine - TurboGrafx 16", "psx": "Sony - PlayStation", "sega32x": "Sega - 32X",
    "sfc": "Nintendo - Super Nintendo Entertainment System", "sms": "Sega - Master System - Mark III",
    "snes": "Nintendo - Super Nintendo Entertainment System", "vb": "Nintendo - Virtual Boy",
    "videopac": "Philips - Videopac+", "wonderswan": "Bandai - WonderSwan",
    "wonderswancolor": "Bandai - WonderSwan Color",
}


class _NoRedirect(urlrequest.HTTPRedirectHandler):
    """Never follow a redirect, so a sign-in cannot be sent elsewhere."""

    def redirect_request(self, *args, **kwargs):
        return None


class _ImageRedirect(urlrequest.HTTPRedirectHandler):
    """Follow a redirect only to https on a listed image host."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        parsed = urlparse.urlsplit(newurl)

        if parsed.scheme != "https" or parsed.hostname not in IMAGE_HOSTS:
            return None

        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _text(value, limit):
    return _SPACE.sub(" ", str(value or "")).strip()[:limit]


def _read_accounts():
    return parse_accounts(app_sign_ins.read(ACCOUNTS_CREDENTIAL))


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


def thumbnail_urls(rom):
    """Public Libretro thumbnail addresses for this game, best first. RetroAssembly asks for the same ones."""
    platform = str(rom.get("platform") or "")
    meta = rom.get("rawGameMetadata")
    libretro = meta.get("libretro") if isinstance(meta, dict) else None
    libretro = libretro if isinstance(libretro, dict) else {}
    system = libretro.get("platform") if isinstance(libretro.get("platform"), str) else ""
    system = _text(system or LIBRETRO_SYSTEMS.get(platform, ""), 80)

    if not system:
        return []

    if "MAME" in system:
        system = "MAME"

    names = []

    for name in (libretro.get("name"), os.path.splitext(str(rom.get("fileName") or ""))[0]):
        name = _text(name, 200) if isinstance(name, str) else ""

        if name and name not in names:
            names.append(name)

    keep = "()',!-._~ "
    urls = [
        LIBRETRO_HOST + "/".join((urlparse.quote(system, safe=keep), kind,
                                  urlparse.quote(_BAD_THUMBNAIL_CHARS.sub("_", name) + ".png", safe=keep)))
        for name in names for kind in THUMBNAIL_TYPES
    ]

    return [url.replace(" ", "%20") for url in urls][:MAX_THUMBNAIL_URLS]


def page_data_roms(body, page="routes/library-roms"):
    """The games in the data of RetroAssembly's game list page, or None if it is not that.

    The format (React Router's turbo-stream) is one flat JSON array: an object is {"_<key index>": value index},
    a list is a list of indexes, a list starting with a string is a typed value, and negative indexes are blanks.
    """
    try:
        values = json.loads(body.split(b"\n", 1)[0])
    except (ValueError, AttributeError):
        return None

    if not isinstance(values, list) or not values:
        return None

    done = {}

    def value(index, depth=0):
        if type(index) is not int or not 0 <= index < len(values) or depth > 24:
            return None

        if index in done:
            return done[index]

        raw = values[index]

        if isinstance(raw, dict):
            out = done[index] = {}

            for key, at in raw.items():
                name = value(int(key[1:]), depth + 1) if key[1:].isdigit() else None

                if isinstance(name, str):
                    out[name] = value(at, depth + 1)
        elif isinstance(raw, list) and raw and isinstance(raw[0], str):
            # A date keeps its number; no other typed value is used here.
            out = done[index] = raw[1] if raw[0] == "D" and len(raw) > 1 else None
        elif isinstance(raw, list):
            out = done[index] = []
            out.extend(value(at, depth + 1) for at in raw)
        else:
            out = done[index] = raw

        return out

    # Only the page's own entry is decoded; the rest of the reply is left alone.
    top = values[0] if isinstance(values[0], dict) else {}

    for key, at in top.items():
        name = value(int(key[1:])) if key[1:].isdigit() else None

        if name != page:
            continue

        route = value(at)
        data = route.get("data") if isinstance(route, dict) else None
        roms = data.get("roms") if isinstance(data, dict) else None

        return roms if isinstance(roms, list) else None

    return None


def map_game(rom):
    """Reduce one launch record to (what the card shows, own box-art file id, public thumbnail urls)."""
    if not isinstance(rom, dict):
        return None, "", []

    rom_id = str(rom.get("id") or "")
    platform = str(rom.get("platform") or "")
    file_name = str(rom.get("fileName") or "")

    if not _ID.fullmatch(rom_id) or not _PLATFORM.fullmatch(platform) or not file_name or "/" in file_name:
        return None, "", []

    title = _text(rom.get("gameName") or os.path.splitext(file_name)[0], TITLE_MAX)

    if not title:
        return None, "", []

    art = _boxart(rom)
    urls = thumbnail_urls(rom)

    return {
        "id": rom_id,
        "title": title,
        "platform": PLATFORM_NAMES.get(platform, platform),
        "playedAt": _played_at(rom.get("lastLaunched")),
        "cover": f"{COVER_ROUTE}{rom_id}" if art or urls else "",
        # RetroAssembly's own page for the game; the browser adds the Arcade address.
        "path": f"/library/platform/{urlparse.quote(platform, safe='')}/rom/{urlparse.quote(file_name, safe='')}",
    }, art, urls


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


def fetch_image(url, opener=None):
    """(bytes, content type) of a public image on a listed host, or None. Nothing is sent but the address."""
    parsed = urlparse.urlsplit(url)

    if parsed.scheme != "https" or parsed.hostname not in IMAGE_HOSTS:
        return None

    opener = opener or urlrequest.build_opener(_ImageRedirect)

    try:
        with opener.open(urlrequest.Request(url, headers={"User-Agent": "KotiBot"}),
                         timeout=IMAGE_TIMEOUT_SECONDS) as response:
            if response.getcode() != 200:
                return None

            body = response.read(MAX_COVER_BYTES + 1)
            content_type = str(response.headers.get("Content-Type") or "").split(";")[0].strip().lower()
    except (urlerror.URLError, OSError, ValueError):
        return None

    if not body or len(body) > MAX_COVER_BYTES or content_type not in IMAGE_TYPES:
        return None

    return body, content_type


def fetch_listing(repo, opener=None):
    """{folder: [file names]} of one Libretro thumbnail repository (GitHub's file list), or None."""
    if not re.fullmatch(r"[A-Za-z0-9_.()+-]{1,80}", repo):
        return None

    opener = opener or urlrequest.build_opener(_ImageRedirect)

    try:
        with opener.open(urlrequest.Request(GITHUB_TREE % repo, headers={
                "User-Agent": "KotiBot", "Accept": "application/vnd.github+json"}),
                timeout=IMAGE_TIMEOUT_SECONDS * 3) as response:
            if response.getcode() != 200:
                return None

            body = response.read(MAX_LISTING_BYTES + 1)

        if not body or len(body) > MAX_LISTING_BYTES:
            return None

        tree = json.loads(body).get("tree")
    except (urlerror.URLError, OSError, ValueError, AttributeError):
        return None

    folders = {}

    for item in tree if isinstance(tree, list) else []:
        path = item.get("path") if isinstance(item, dict) else None
        folder, _, name = path.partition("/") if isinstance(path, str) else ("", "", "")

        if folder in THUMBNAIL_TYPES and name.lower().endswith(".png") and "/" not in name:
            folders.setdefault(folder, []).append(name)

    return folders or None


def _plain(name):
    """A game's name without region tags, case or punctuation, so 'Joust (USA)' matches 'Joust'."""
    name = re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", os.path.splitext(name)[0])

    return re.sub(r"[^a-z0-9]+", "", name.lower())


def closest_name(wanted, names):
    """The listed file that is this game under another region or spelling, preferring USA and World."""
    target = _plain(wanted)

    if not target:
        return None

    matches = [name for name in names if _plain(name) == target]

    if not matches:
        return None

    matches.sort(key=lambda name: (0 if "(USA" in name or "(World" in name else 1, len(name), name))

    return matches[0]


class ArcadeShelf:
    def __init__(self, base_url, *, accounts=None, web=None, clock=time.monotonic, image=None, listing=None):
        self.base_url = base_url
        self._accounts = accounts or _read_accounts
        self._web = web or RetroAssembly(base_url)
        self._image = image or fetch_image
        self._listing = listing or fetch_listing
        self._listings = {}
        self._clock = clock
        self._lock = Lock()
        self._image_lock = Lock()
        self._misses = {}
        self._cards = {}
        self._art = {}
        self._tokens = {}
        self._covers = OrderedDict()
        self._fetching = {}
        self._warming = set()
        self._last_reason = ""
        self._found = {}
        self._searching = {}
        self._added_failed = False
        self._lists_held = ShelfLists(clock, CACHE_SECONDS, Unavailable, self._note)
        self._outside = BoundedSemaphore(OUTSIDE_WAITERS)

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
        body = self._call(account, f"/api/v1/launch_records?page=1&page_size={SHOWN}")[1]

        try:
            roms = json.loads(body).get("roms")
        except (ValueError, AttributeError):
            raise Unavailable("bad_reply") from None

        if not isinstance(roms, list):
            raise Unavailable("bad_reply")

        art = {}
        # One entry per game, newest first (RetroAssembly groups the launches itself).
        games = self._games(roms[:SHOWN], art)
        added = self._games(self._added(account)[:ADDED_SHOWN], art)

        return {"ok": True, "available": True, "games": games, "added": added,
                "seed": watermark_seed(account[0])}, art

    @staticmethod
    def _games(roms, art):
        """What the card shows for these games; their art is noted in ``art``."""
        games = []

        for game, file_id, urls in map(map_game, roms):
            if not game:
                continue

            games.append(game)

            if file_id or urls:
                art[game["id"]] = (file_id, urls)

        return games

    def _added(self, account):
        """The newest games in the library. If this cannot be read, the rest of the card still shows."""
        try:
            roms = page_data_roms(self._call(account, ADDED_PATH, MAX_PAGE_DATA_BYTES)[1])
        except Unavailable:
            roms = None

        if (roms is None) != self._added_failed:
            self._added_failed = roms is None

            if self._added_failed:
                LOGGER.warning("Arcade card: recently added games could not be read")

        return roms or []

    def search(self, email, query):
        """Games RetroAssembly finds for this person. Nothing typed is kept or logged."""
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
            try:
                body = self._call(account, "/api/v1/roms/search?" + urlparse.urlencode(
                    {"query": text, "page_size": SEARCH_LIMIT}), MAX_PAGE_DATA_BYTES)[1]
                roms = json.loads(body).get("roms")

                if not isinstance(roms, list):
                    raise Unavailable("bad_reply")
            except (Unavailable, ValueError, AttributeError):
                return {"ok": True, "available": False, "reason": "unavailable"}

        art = {}
        items = self._games(roms[:SEARCH_LIMIT], art)
        self._remember_art(key, art)

        return {"ok": True, "available": True, "items": items}

    def _remember_art(self, key, art):
        """Games outside the card's own lists whose covers may be asked for."""
        with self._lock:
            seen = self._found.setdefault(key, OrderedDict())

            for rom_id, held in art.items():
                seen.pop(rom_id, None)
                seen[rom_id] = held

            while len(seen) > FOUND_ENTRIES:
                seen.popitem(last=False)

    def _favorites(self, account, key):
        roms = page_data_roms(
            self._call(account, FAVORITES_PATH, MAX_PAGE_DATA_BYTES)[1], "routes/library-favorites")

        if roms is None:
            raise Unavailable("bad_reply")

        art = {}
        games = self._games(roms[:ADDED_SHOWN], art)
        self._remember_art(key, art)

        return games

    def _note(self, reason):
        # Log only transitions, never details.
        if reason != self._last_reason:
            self._last_reason = reason

            if reason:
                LOGGER.warning("Arcade card unavailable: %s", reason)

    def card(self, email, lists=()):
        account = self.account_for(email)
        payload = self._card(email)

        if not account or "fav" not in lists or not payload.get("available"):
            return payload

        key = self._key(account)

        return {**payload, "more": {"fav": self._lists_held.get(key, "fav", lambda: self._favorites(account, key))}}

    def _card(self, email):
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
                    self._art[key] = art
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

    def _near(self, url):
        """The same game under the name Libretro files it as (region tags, spelling), from its file list."""
        parts = urlparse.urlsplit(url).path.split("/")

        if len(parts) != 4 or parts[2] not in THUMBNAIL_TYPES:
            return None

        repo = urlparse.unquote(parts[1]).replace(" ", "_")
        kind, name = parts[2], urlparse.unquote(parts[3])
        names = self._listing_of(repo).get(kind, [])
        pick = closest_name(name, names)

        if not pick:
            return None

        return self._image(GITHUB_RAW % repo + kind + "/" + urlparse.quote(pick, safe="()'!-._~ ").replace(" ", "%20"))

    def _listing_of(self, repo):
        now = self._clock()

        with self._lock:
            held = self._listings.get(repo)

        if held and now - held[0] < LISTING_SECONDS:
            return held[1]

        folders = self._listing(repo)

        with self._lock:
            self._listings[repo] = (now, folders or {})

            while len(self._listings) > LISTING_CACHE_ENTRIES:
                self._listings.pop(next(iter(self._listings)))

        return folders or {}

    def cover(self, email, rom_id):
        """(bytes, content type) for the box art of a game on this person's card or search results, or None."""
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
            held = self._art.get(key, {}).get(rom_id) or self._found.get(key, {}).get(rom_id)

        if not held:
            return None

        file_id, urls = held
        cached_key = (key, rom_id)

        with self._lock:
            cached = self._covers.get(cached_key)
            missed = self._misses.get(cached_key)

        if cached:
            return cached

        # A game with no art anywhere is not asked again for an hour.
        if missed is not None and self._clock() - missed < MISS_SECONDS:
            return None

        found = None
        answered = True

        if file_id:
            try:
                content_type, body = self._call(
                    account, "/api/v1/files/" + urlparse.quote(file_id, safe=""), MAX_COVER_BYTES)

                if content_type in IMAGE_TYPES and body:
                    found = (body, content_type)
            except Unavailable:
                answered = False

        if not found and urls:
            if not self._outside.acquire(blocking=False):
                return None

            try:
                # One outside fetch at a time, so a cold page cannot fill the request threads.
                with self._image_lock:
                    for url in urls:
                        found = self._image(url) or self._near(url)

                        if found:
                            break
            finally:
                self._outside.release()

        with self._lock:
            if found:
                self._covers[cached_key] = found

                while len(self._covers) > COVER_CACHE_ENTRIES:
                    self._covers.popitem(last=False)
            elif answered:
                self._misses[cached_key] = self._clock()

                while len(self._misses) > MAX_CACHE_ENTRIES:
                    self._misses.pop(next(iter(self._misses)))

        return found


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
        response = jsonify(shelf.card(current_email(), wanted_lists(request.args.get("lists"), EXTRA_LISTS)))
        response.headers["Cache-Control"] = "no-store"

        return response

    @app.route("/api/shelves/arcade/search", methods=["GET"])
    def api_arcade_search():
        response = jsonify(shelf.search(current_email(), request.args.get("q", "")))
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
