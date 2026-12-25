"""Steam recently played card for the dashboard Home page, and the account link behind it.

The games live on the main PC, not here. KotiBot asks Steam's public Web API which games each linked person
played in the last two weeks, and shows that. Nothing runs on the PC.

Linking uses Steam's own sign-in (OpenID 2.0): the person signs in on steamcommunity.com and Steam hands back only
their SteamID. KotiBot never sees a Steam password. The link is kept per KotiBot person in the private app sign-ins
file (``steam-accounts``). One Web API key for the whole home is saved once by an Admin (``steam-key``, in the same
file, never sent to a browser). The card reads only games Steam itself shows publicly (the person's own
"Game details" privacy setting decides).

Box art is Steam's public library art. The browser here never contacts another site, so KotiBot fetches it from
a short list of hosts and serves it from its own cache. Every failure yields an "unavailable" answer; no detail,
URL or key reaches the browser or the log.
"""

from __future__ import annotations

from collections import OrderedDict
import logging
import json
import re
import secrets
import time
from threading import Lock
from urllib import error as urlerror
from urllib import parse as urlparse
from urllib import request as urlrequest

from flask import Response, jsonify, request

from server_core import app_sign_ins
from subsystems.media.calibre_shelf import Unavailable
from subsystems.media.shelf_lists import ShelfLists, wanted_lists


LOGGER = logging.getLogger(__name__)

LINKS_CREDENTIAL = "steam-accounts"
KEY_CREDENTIAL = "steam-key"

API_HOST = "https://api.steampowered.com"
OPENID_URL = "https://steamcommunity.com/openid/login"
OPENID_NS = "http://specs.openid.net/auth/2.0"
IDENTIFIER_SELECT = OPENID_NS + "/identifier_select"
CLAIMED_ID = re.compile(r"https://steamcommunity\.com/openid/id/(\d{17})")
STEAM_ID = re.compile(r"\d{17}")
APP_ID = re.compile(r"\d{1,10}")
KEY_FORMAT = re.compile(r"[0-9A-Fa-f]{32}")
# A well-known public profile, used only to ask Steam whether a saved Web API key is accepted.
KEY_PROBE_ID = "76561197960435530"
REQUIRED_SIGNED = ("op_endpoint", "claimed_id", "identity", "return_to", "response_nonce", "assoc_handle")

COVER_ROUTE = "/api/shelves/steam/cover/"
STATE_COOKIE = "kotibot_steam_state"
SHOWN = 12
CACHE_SECONDS = 20
STALE_SECONDS = 6 * 60 * 60
TIMEOUT_SECONDS = 6
MAX_BYTES = 256 * 1024
MAX_COVER_BYTES = 2 * 1024 * 1024
IMAGE_TIMEOUT_SECONDS = 3
# A whole library's names and hours; it changes slowly and is large, so it is read at most this often.
MAX_OWNED_BYTES = 4 * 1024 * 1024
OWNED_SECONDS = 10 * 60
EXTRA_LISTS = ("most",)
MAX_CACHE_ENTRIES = 64
COVER_CACHE_ENTRIES = 64
MISS_SECONDS = 60 * 60
PENDING_SECONDS = 10 * 60
MAX_PENDING = 64
TITLE_MAX = 120
NAME_MAX = 64

IMAGE_TYPES = frozenset({"image/jpeg", "image/png", "image/webp"})
IMAGE_HOSTS = frozenset({"cdn.cloudflare.steamstatic.com", "cdn.akamai.steamstatic.com"})
COVER_PATHS = ("library_600x900.jpg", "header.jpg")
COVER_URL = "https://cdn.cloudflare.steamstatic.com/steam/apps/%s/%s"

_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


class _NoRedirect(urlrequest.HTTPRedirectHandler):
    """Never follow a redirect, so a key or a sign-in answer cannot be sent elsewhere."""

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
    return _CONTROL.sub("", str(value or "")).strip()[:limit]


def shared_key():
    """The household Web API key, or ''."""
    entry = app_sign_ins.shared(KEY_CREDENTIAL)
    key = entry.get("key") if isinstance(entry, dict) else ""

    return key if isinstance(key, str) and KEY_FORMAT.fullmatch(key) else ""


def link_for(email):
    """This person's linked Steam account as {steamid, name}, or None."""
    entry = app_sign_ins.connected(LINKS_CREDENTIAL, str(email or "").strip().lower())

    if isinstance(entry, dict) and STEAM_ID.fullmatch(str(entry.get("steamid") or "")):
        return {"steamid": entry["steamid"], "name": _text(entry.get("name"), NAME_MAX)}

    return None


class SteamWeb:
    """Steam's Web API: JSON over https to api.steampowered.com only, redirects never followed."""

    def __init__(self, opener=None):
        self._opener = opener or urlrequest.build_opener(urlrequest.ProxyHandler({}), _NoRedirect)

    def get(self, key, path, params, max_bytes=MAX_BYTES):
        query = urlparse.urlencode({"key": key, **params, "format": "json"})

        try:
            with self._opener.open(urlrequest.Request(f"{API_HOST}{path}?{query}", headers={"User-Agent": "KotiBot"}),
                                   timeout=TIMEOUT_SECONDS) as response:
                body = response.read(max_bytes + 1)
        except urlerror.HTTPError as problem:
            raise Unavailable("key" if problem.code in (401, 403) else "rate" if problem.code == 429
                              else "http_%d" % problem.code) from None
        except (urlerror.URLError, OSError, ValueError):
            raise Unavailable("network") from None

        if len(body) > max_bytes:
            raise Unavailable("too_big")

        try:
            reply = json.loads(body)
        except ValueError:
            raise Unavailable("bad_reply") from None

        if not isinstance(reply, dict):
            raise Unavailable("bad_reply")

        return reply

    def summary(self, key, steamid):
        """The player's public profile row from Steam, or {}."""
        players = (self.get(key, "/ISteamUser/GetPlayerSummaries/v2/", {"steamids": steamid})
                   .get("response") or {}).get("players")

        return players[0] if isinstance(players, list) and players and isinstance(players[0], dict) else {}

    def recent(self, key, steamid):
        """(games, visible): the recently played games, and whether Steam shows this person's games at all."""
        reply = self.get(key, "/IPlayerService/GetRecentlyPlayedGames/v1/",
                         {"steamid": steamid, "count": SHOWN}).get("response")
        reply = reply if isinstance(reply, dict) else {}
        games = reply.get("games") if isinstance(reply.get("games"), list) else []

        return [game for game in games if isinstance(game, dict)], "total_count" in reply


    def owned(self, key, steamid):
        """Every game this person owns or has played, with its hours, where Steam shows them."""
        reply = self.get(key, "/IPlayerService/GetOwnedGames/v1/",
                         {"steamid": steamid, "include_appinfo": 1, "include_played_free_games": 1},
                         MAX_OWNED_BYTES).get("response")
        games = reply.get("games") if isinstance(reply, dict) else None

        return [game for game in games if isinstance(game, dict)] if isinstance(games, list) else []


def fetch_image(url, opener=None):
    """(bytes, content type) of a public image on a listed host, or None. Nothing is sent but the address."""
    parsed = urlparse.urlsplit(url)

    if parsed.scheme != "https" or parsed.hostname not in IMAGE_HOSTS:
        return None

    opener = opener or urlrequest.build_opener(urlrequest.ProxyHandler({}), _ImageRedirect)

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


def _minutes(value):
    return value if type(value) is int and 0 <= value < 10 ** 7 else 0


class SteamShelf:
    def __init__(self, *, web=None, image=None, key=None, link=None, clock=time.monotonic):
        self.web = web or SteamWeb()
        self._image = image or fetch_image
        self._key = key or shared_key
        self._link = link or link_for
        self._clock = clock
        self._lock = Lock()
        self._cards = {}
        self._known = {}
        self._listed = {}
        self._lists_held = ShelfLists(clock, OWNED_SECONDS, Unavailable, self._note)
        self._covers = OrderedDict()
        self._misses = {}
        self._last_reason = ""

    def _note(self, reason):
        # Log only transitions, never details.
        if reason != self._last_reason:
            self._last_reason = reason

            if reason:
                LOGGER.warning("Steam card unavailable: %s", reason)

    @staticmethod
    def _games(recent):
        """The recently played games in Steam's order, once each."""
        games, seen = [], set()

        for row in recent:
            appid = str(row.get("appid") or "")
            title = _text(row.get("name"), TITLE_MAX)

            if APP_ID.fullmatch(appid) and title and appid not in seen:
                seen.add(appid)
                games.append({"appid": appid, "title": title, "minutes": _minutes(row.get("playtime_2weeks")),
                              "cover": COVER_ROUTE + appid})

        return games[:SHOWN]

    def _most_played(self, email, key, steamid):
        rows = sorted(self.web.owned(key, steamid), key=lambda row: -_minutes(row.get("playtime_forever")))
        games = self._games([{**row, "playtime_2weeks": row.get("playtime_forever")}
                             for row in rows if _minutes(row.get("playtime_forever"))][:SHOWN])

        with self._lock:
            self._listed[email] = {game["appid"] for game in games}

        return [{**game, "total": True} for game in games]

    def _fresh(self, key, steamid):
        """(payload, visible): the card's games, and whether Steam shows this person's games at all."""
        recent, visible = self.web.recent(key, steamid)
        games = self._games(recent)

        return {"ok": True, "available": bool(games), "games": games}, visible

    def check(self, email):
        """What Steam shows for this person right now, for the settings page. Never cached."""
        link, key = self._link(email), self._key()

        if not link or not key:
            return None

        profile = self.web.summary(key, link["steamid"])
        visible = self._fresh(key, link["steamid"])[1]

        return {"profile_public": profile.get("communityvisibilitystate") == 3, "games_visible": visible}

    def card(self, email, lists=()):
        payload = self._card(email)
        link, key = self._link(email), self._key()

        if "most" not in lists or not link or not key:
            return payload

        steamid = link["steamid"]
        games = self._lists_held.get((email, steamid), "most", lambda: self._most_played(email, key, steamid))

        if not games:
            return payload

        # Nothing played in two weeks still leaves the all-time list to show.
        return {"ok": True, "games": [], "name": link["name"], **payload, "available": True, "more": {"most": games}}

    def _card(self, email):
        link, key = self._link(email), self._key()

        if not link or not key:
            return {"ok": True, "available": False}

        steamid = link["steamid"]

        with self._lock:
            hit = self._cards.get(steamid)

        if hit and self._clock() - hit[0] < CACHE_SECONDS:
            return hit[1]

        try:
            payload = {**self._fresh(key, steamid)[0], "name": link["name"]}
            self._note("")
        except Unavailable as problem:
            self._note(problem.reason)
            hit = hit if hit and self._clock() - hit[0] < STALE_SECONDS else None
            payload = hit[1] if hit and hit[1].get("available") else {"ok": True, "available": False,
                                                                       "reason": "unavailable"}

        with self._lock:
            if steamid not in self._cards and len(self._cards) >= MAX_CACHE_ENTRIES:
                self._cards.pop(next(iter(self._cards)))

            self._cards[steamid] = (self._clock(), payload)
            self._known[email] = {game["appid"] for game in payload.get("games", [])}

        return payload

    def cover(self, email, appid):
        """(bytes, type) of a game's art, only for a game this person's card shows."""
        if not APP_ID.fullmatch(str(appid)):
            return None

        with self._lock:
            if appid not in self._known.get(email, ()) and appid not in self._listed.get(email, ()):
                return None

            held = self._covers.get(appid)

            if held:
                self._covers.move_to_end(appid)
                return held

            if self._clock() - self._misses.get(appid, -MISS_SECONDS) < MISS_SECONDS:
                return None

        found = None

        for name in COVER_PATHS:
            found = self._image(COVER_URL % (appid, name))

            if found:
                break

        with self._lock:
            if found:
                self._covers[appid] = found

                while len(self._covers) > COVER_CACHE_ENTRIES:
                    self._covers.popitem(last=False)
            else:
                if len(self._misses) >= COVER_CACHE_ENTRIES:
                    self._misses.pop(next(iter(self._misses)))

                self._misses[appid] = self._clock()

        return found


class SteamLinker:
    """Steam's OpenID 2.0 sign-in: proves a person owns a SteamID without any password reaching KotiBot."""

    def __init__(self, *, verify=None, clock=time.monotonic):
        self._verify = verify or self._ask_steam
        self._clock = clock
        self._lock = Lock()
        self._pending = {}

    @staticmethod
    def _ask_steam(fields):
        data = urlparse.urlencode({**fields, "openid.mode": "check_authentication"}).encode()
        opener = urlrequest.build_opener(urlrequest.ProxyHandler({}), _NoRedirect)

        try:
            with opener.open(urlrequest.Request(OPENID_URL, data=data, headers={
                    "Content-Type": "application/x-www-form-urlencoded", "User-Agent": "KotiBot"}),
                    timeout=TIMEOUT_SECONDS) as response:
                body = response.read(MAX_BYTES).decode("utf-8", "replace")
        except (urlerror.URLError, OSError, ValueError):
            raise Unavailable("network") from None

        return any(line.strip() == "is_valid:true" for line in body.splitlines())

    def begin(self, email, origin):
        """(address, state): where to send the person on steamcommunity.com, and the state to bind to their browser."""
        nonce = secrets.token_urlsafe(24)
        return_to = f"{origin}/api/steam/return?state={nonce}"

        with self._lock:
            now = self._clock()
            self._pending = {name: row for name, row in self._pending.items() if row[2] > now}

            while len(self._pending) >= MAX_PENDING:
                self._pending.pop(next(iter(self._pending)))

            self._pending[nonce] = (email, return_to, now + PENDING_SECONDS, origin)

        address = OPENID_URL + "?" + urlparse.urlencode({
            "openid.ns": OPENID_NS, "openid.mode": "checkid_setup", "openid.return_to": return_to,
            "openid.realm": origin, "openid.identity": IDENTIFIER_SELECT, "openid.claimed_id": IDENTIFIER_SELECT})

        return address, nonce

    def finish(self, args, bound):
        """(email, steamid, origin) once Steam confirms the sign-in this browser started; None for anything else.

        The person's session cookie is SameSite=Strict, so it does not come back with Steam's redirect. The
        browser is recognised by a short-lived cookie set when the link was started, which must equal the state.
        """
        state = str(args.get("state") or "")

        with self._lock:
            row = self._pending.pop(state, None)

        if not row or row[2] <= self._clock() or not bound or not secrets.compare_digest(str(bound), state):
            return None

        fields = {name: value for name, value in args.items() if name.startswith("openid.")}
        claimed = CLAIMED_ID.fullmatch(str(fields.get("openid.claimed_id") or ""))
        signed = str(fields.get("openid.signed") or "").split(",")

        if (fields.get("openid.mode") != "id_res" or fields.get("openid.ns") != OPENID_NS
                or fields.get("openid.op_endpoint") != OPENID_URL or fields.get("openid.return_to") != row[1]
                or not claimed or fields.get("openid.identity") != fields.get("openid.claimed_id")
                or any(name not in signed for name in REQUIRED_SIGNED)):
            return None

        try:
            valid = self._verify(fields)
        except Unavailable:
            return None

        return (row[0], claimed.group(1), row[3]) if valid else None


def register_steam_routes(app, context=None):
    context = context or {}
    security = context.get("security")
    shelf = context.get("shelf") or SteamShelf()
    web = shelf.web
    linker = context.get("linker") or SteamLinker()
    app.config["KOTIBOT_STEAM_SHELF"] = shelf

    def current_email():
        return security.dashboard_session_email() if security else ""

    def is_admin():
        return bool(security) and security.dashboard_session_role() == "admin"

    def refused(error, status):
        return jsonify({"ok": False, "error": error}), status

    def limited(name, count, seconds):
        return bool(security) and security._rate_limit(f"steam:{name}:{current_email()}", count, seconds)

    def own_origin(value):
        """The page's own address, only when it is the host this request came to."""
        parts = urlparse.urlsplit(str(value or ""))

        if parts.scheme not in ("http", "https") or not parts.netloc or parts.netloc != request.host \
                or parts.path not in ("", "/") or parts.query or parts.fragment:
            return ""

        return f"{parts.scheme}://{parts.netloc}"

    def status_of(email):
        link, key = link_for(email), shared_key()
        reply = {"ok": True, "ready": bool(key), "linked": bool(link), "name": link["name"] if link else ""}

        if is_admin():
            reply["key_saved"] = bool(key)

        return reply

    @app.get("/api/steam")
    def api_steam_status():
        email = current_email()

        if not email:
            return refused("account_required", 403)

        reply = status_of(email)

        if reply["linked"] and reply["ready"]:
            try:
                seen = shelf.check(email)
            except Unavailable:
                seen = None

            if seen:
                reply.update(seen)

        response = jsonify(reply)
        response.headers["Cache-Control"] = "no-store"

        return response

    @app.post("/api/steam/key")
    def api_steam_key():
        email = current_email()

        if not email:
            return refused("account_required", 403)

        if not is_admin():
            return refused("not_allowed", 403)

        data = request.get_json(silent=True) or {}

        if data.get("remove"):
            app_sign_ins.store_shared(KEY_CREDENTIAL, None)
            security.audit("steam_key_removed", status=200, email=email)

            return jsonify(status_of(email))

        key = str(data.get("key") or "").strip()

        if not KEY_FORMAT.fullmatch(key):
            return refused("key_incomplete", 400)

        if limited("key", 10, 300):
            return refused("too_many_attempts", 429)

        try:
            web.summary(key, KEY_PROBE_ID)
        except Unavailable as problem:
            return refused("key_refused" if problem.reason == "key" else "steam_unreachable",
                           400 if problem.reason == "key" else 502)

        app_sign_ins.store_shared(KEY_CREDENTIAL, {"key": key})
        security.audit("steam_key_saved", status=200, email=email)

        return jsonify(status_of(email))

    @app.post("/api/steam/start")
    def api_steam_start():
        email = current_email()

        if not email:
            return refused("account_required", 403)

        if not shared_key():
            return refused("not_set_up", 409)

        origin = own_origin((request.get_json(silent=True) or {}).get("origin"))

        if not origin:
            return refused("bad_origin", 400)

        if limited("start", 10, 300):
            return refused("too_many_attempts", 429)

        address, state = linker.begin(email, origin)
        response = jsonify({"ok": True, "url": address})
        response.set_cookie(STATE_COOKIE, state, max_age=PENDING_SECONDS, httponly=True, samesite="Lax",
                            secure=origin.startswith("https"), path="/api/steam")

        return response

    @app.get("/api/steam/return")
    def api_steam_return():
        done = linker.finish(request.args, request.cookies.get(STATE_COOKIE, ""))

        if done and done[0] not in security.dashboard_users():
            done = None

        if done:
            email, steamid = done[0], done[1]

            try:
                name = web.summary(shared_key(), steamid).get("personaname")
            except Unavailable:
                name = ""

            app_sign_ins.store(LINKS_CREDENTIAL, email, {"steamid": steamid, "name": _text(name, NAME_MAX)})
            security.audit("steam_linked", status=200, email=email)

        # The session cookie is SameSite=Strict, so it is not sent on a redirect that started at Steam. A page that
        # moves on by itself makes the next request same-site. It is told only whether it worked; the SteamID is
        # never put in an address.
        outcome = "linked" if done else "failed"
        response = Response('<!doctype html><meta charset="utf-8">'
                            f'<meta http-equiv="refresh" content="0;url=/?steam={outcome}">'
                            f'<title>KotiBot</title><a href="/?steam={outcome}">Continue</a>', mimetype="text/html")
        response.headers["Cache-Control"] = "no-store"
        response.delete_cookie(STATE_COOKIE, path="/api/steam")

        return response

    @app.post("/api/steam/unlink")
    def api_steam_unlink():
        email = current_email()

        if not email:
            return refused("account_required", 403)

        app_sign_ins.store(LINKS_CREDENTIAL, email, None)
        security.audit("steam_unlinked", status=200, email=email)

        return jsonify(status_of(email))

    @app.get("/api/shelves/steam/card")
    def api_steam_card():
        response = jsonify(shelf.card(current_email(), wanted_lists(request.args.get("lists"), EXTRA_LISTS)))
        response.headers["Cache-Control"] = "no-store"

        return response

    @app.get(COVER_ROUTE + "<appid>")
    def api_steam_cover(appid):
        found = shelf.cover(current_email(), appid)

        if found is None:
            return jsonify({"ok": False, "error": "not_found"}), 404

        response = Response(found[0], mimetype=found[1])
        response.headers["Cache-Control"] = "private, max-age=300"

        return response
