"""Jellyfin "Continue watching" shelf for the dashboard Home page.

KotiBot signs in to Jellyfin as one non-administrator account, reads that
account's resume list, and proxies the poster images, so the browser never
holds a Jellyfin token and every request stays behind the dashboard login.

The shelf is off unless ``KOTIBOT_JELLYFIN_URL`` is set. The account name and
password come from protected credential files, never from the environment.
Every failure yields an "unavailable" answer; no failure detail, URL or
credential reaches the browser or the log.
"""

from __future__ import annotations

from collections import OrderedDict
import json
import logging
import os
import re
import time
from threading import Lock
import unicodedata
from urllib import error as urlerror
from urllib import parse as urlparse
from urllib import request as urlrequest

from flask import Response, jsonify, request

from server_core.credentials import CredentialMissingError, read_text_credential
from subsystems.media.shelf_lists import ShelfLists, wanted_lists


LOGGER = logging.getLogger(__name__)

URL_ENVIRONMENT = "KOTIBOT_JELLYFIN_URL"
USERNAME_CREDENTIAL = "jellyfin-username"
PASSWORD_CREDENTIAL = "jellyfin-password"

CACHE_SECONDS = 30
TIMEOUT_SECONDS = 6
ITEM_LIMIT = 12
# Enough for five rows of covers on a wide card.
ADDED_LIMIT = 40
SEARCH_LIMIT = 200
QUERY_MAX = 80
OVERVIEW_MAX_CHARS = 400
IMAGE_MAX_WIDTH = 320
IMAGE_CACHE_ENTRIES = 64
# The Theater page's full-screen picture: larger than a poster, and only a few are kept in memory.
BACKDROP_MAX_WIDTH = 1920
BACKDROP_CACHE_ENTRIES = 16
# A film with several backdrops shows them side by side; more than this adds nothing on screen.
BACKDROP_LIMIT = 5
MAX_BACKDROP_BYTES = 4 * 1024 * 1024
MAX_JSON_BYTES = 2 * 1024 * 1024
MAX_IMAGE_BYTES = 2 * 1024 * 1024
TICKS_PER_MINUTE = 600_000_000
# The Theater page's whole-film list. Read rarely, so kept longer than the card's lists.
LIBRARY_LIMIT = 600
LIBRARY_CACHE_SECONDS = 300
# Films are asked for a page at a time: with their credits, the whole list is too big for one answer.
LIBRARY_PAGE = 100
MAX_LIBRARY_PAGE_BYTES = 8 * 1024 * 1024
# Films and series together: everything the search looks through.
INDEX_LIMIT = 5000
INDEX_FIELDS = "ProductionYear,Genres,People,Overview,OriginalTitle,Studios,Tags,Taglines"
TITLE_KEYS = (
    "id", "title", "subtitle", "year", "image", "genres", "favorite", "directors", "cast", "runtime_minutes",
    "percent",
)
# How many shelves (collections) and playlists the Theater filters read the contents of.
MEMBERSHIP_LIMIT = 40
GENRE_LIMIT = 4
CAST_LIMIT = 5
DIRECTOR_LIMIT = 2
NAME_MAX_CHARS = 80
RATING_MAX_CHARS = 12
# What the hero's detail fields need from Jellyfin, beyond year and overview.
DETAIL_FIELDS = "ProductionYear,Overview,Genres,People,OfficialRating,CommunityRating,MediaStreams"

ALLOWED_IMAGE_TYPES = frozenset({"image/jpeg", "image/png", "image/webp"})
_ITEM_ID_RE = re.compile(r"^[0-9a-f]{32}$")
_TAG_RE = re.compile(r"^[0-9A-Za-z_-]{1,64}$")
_CLIENT = (
    'Client="KotiBot", Device="KotiBot", '
    'DeviceId="kotibot-dashboard-shelf", Version="1"'
)

IMAGE_ROUTE = "/api/shelves/jellyfin/image/"
PROGRESS_ROUTE = "/api/shelves/jellyfin/progress/"
# The card's extra categories. All are the shared account's own view of the library.
EXTRA_LISTS = ("next", "fav", "collections", "playlists")
BACKDROP_ROUTE = "/api/shelves/jellyfin/backdrop/"


class ShelfUnavailable(Exception):
    """A shelf request failed. Carries only a short reason code."""

    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


class _NoRedirect(urlrequest.HTTPRedirectHandler):
    """Never follow a redirect, so the token cannot be sent elsewhere."""

    def redirect_request(self, *args, **kwargs):
        return None


def normalize_base_url(value):
    """Return ``scheme://host[:port]`` for a valid configured URL, else ''."""
    text = str(value or "").strip()

    if not text:
        return ""

    try:
        parsed = urlparse.urlsplit(text)
        port = parsed.port
    except ValueError:
        return ""

    if (
        parsed.scheme not in ("http", "https")
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path not in ("", "/")
        or parsed.query
        or parsed.fragment
    ):
        return ""

    host = parsed.hostname

    if ":" in host:
        host = f"[{host}]"

    return f"{parsed.scheme}://{host}" + (f":{port}" if port else "")


def clean_item_id(value):
    text = str(value or "").replace("-", "").lower()
    return text if _ITEM_ID_RE.match(text) else ""


def _number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None

    return value


def _short_text(value, limit):
    return " ".join(str(value or "").split())[:limit]


def _names(people, kind, limit):
    """The names of one kind of credit (Director, Actor), in Jellyfin's order, once each."""
    found = []

    if not isinstance(people, list):
        return found

    for person in people:
        if not isinstance(person, dict) or person.get("Type") != kind:
            continue

        name = _short_text(person.get("Name"), NAME_MAX_CHARS)

        if name and name not in found:
            found.append(name)

        if len(found) >= limit:
            break

    return found


def _portraits(raw, names):
    """{name: picture address} for the credited people Jellyfin has a picture of."""
    found = {}

    for person in raw.get("People") if isinstance(raw.get("People"), list) else []:
        if not isinstance(person, dict):
            continue

        name = _short_text(person.get("Name"), NAME_MAX_CHARS)
        person_id = clean_item_id(person.get("Id"))
        tag = str(person.get("PrimaryImageTag") or "")

        if name in names and person_id and _TAG_RE.match(tag):
            found[name] = f"{IMAGE_ROUTE}{person_id}?" + urlparse.urlencode({"tag": tag})

    return found


_APOSTROPHES = re.compile("['\u2019]")
_WORD_RE = re.compile(r"[^\W_]+")


def _plain(value):
    """Lower case without accents, so "Amelie" finds "Amélie"."""
    text = unicodedata.normalize("NFKD", str(value or ""))

    return "".join(char for char in text if not unicodedata.combining(char)).casefold()


def _search_words(*texts):
    """The whole words of some texts. "Ocean's" is found by "ocean" and by "oceans"."""
    found = set()

    for value in texts:
        text = _plain(value)
        found.update(_WORD_RE.findall(text))
        found.update(_WORD_RE.findall(_APOSTROPHES.sub("", text)))

    return found


def _query_words(text):
    return set(_WORD_RE.findall(_APOSTROPHES.sub("", _plain(text))))


def _search_texts(raw):
    """Everything about a title that a search looks through, apart from its name."""
    listed = lambda key: raw.get(key) if isinstance(raw.get(key), list) else []
    named = lambda key: [entry.get("Name") for entry in listed(key) if isinstance(entry, dict)]

    return [
        raw.get("ProductionYear"), raw.get("Overview"), *listed("Genres"), *listed("Tags"),
        *listed("Taglines"), *named("People"), *named("Studios"),
    ]


_CHANNEL_LABELS = {1: "1.0", 2: "2.0", 6: "5.1", 7: "6.1", 8: "7.1"}


def _picture_badges(stream):
    """Resolution and dynamic range of the main video stream, as short labels."""
    badges = []
    width = _number(stream.get("Width")) or 0
    height = _number(stream.get("Height")) or 0

    if width >= 3600 or height >= 2000:
        badges.append("4K")
    elif width >= 1800 or height >= 1000:
        badges.append("1080p")
    elif width >= 1200 or height >= 700:
        badges.append("720p")

    kind = str(stream.get("VideoRangeType") or stream.get("VideoRange") or "").upper()

    if "DOVI" in kind:
        badges.append("Dolby Vision")

    if "HDR10PLUS" in kind:
        badges.append("HDR10+")
    elif "HDR10" in kind:
        badges.append("HDR10")
    elif "HLG" in kind:
        badges.append("HLG")
    elif kind == "HDR" and "Dolby Vision" not in badges:
        badges.append("HDR")

    return badges


def _sound_badges(stream):
    """The Dolby format and channel layout of the default audio stream, as short labels."""
    badges = []
    codec = str(stream.get("Codec") or "").lower()
    words = " ".join(
        str(stream.get(key) or "") for key in ("AudioSpatialFormat", "Profile", "DisplayTitle", "Title")
    ).lower()

    if "atmos" in words:
        badges.append("Dolby Atmos")
    elif codec == "truehd":
        badges.append("Dolby TrueHD")
    elif codec in ("ac3", "eac3"):
        badges.append("Dolby Digital")

    channels = _number(stream.get("Channels"))

    if channels and int(channels) in _CHANNEL_LABELS:
        badges.append(_CHANNEL_LABELS[int(channels)])

    return badges


def _split_badges(streams):
    """(picture labels, sound labels) for a film's streams."""
    if not isinstance(streams, list):
        return [], []

    streams = [stream for stream in streams if isinstance(stream, dict)]
    video = next((s for s in streams if s.get("Type") == "Video"), None)
    audio = [s for s in streams if s.get("Type") == "Audio"]
    sound = next((s for s in audio if s.get("IsDefault")), audio[0] if audio else None)

    return (_picture_badges(video) if video else []), (_sound_badges(sound) if sound else [])


def quality_badges(streams):
    """Short labels for how a film looks and sounds: 4K, Dolby Vision, Dolby Atmos, 7.1."""
    picture, sound = _split_badges(streams)

    return picture + sound


def sound_badges(streams):
    """Only the sound labels of quality_badges, so the page can mark them with a speaker."""
    return _split_badges(streams)[1]


def _genres(raw):
    """Every genre Jellyfin gives a film, in its order."""
    genres = [
        _short_text(genre, NAME_MAX_CHARS)
        for genre in (raw.get("Genres") if isinstance(raw.get("Genres"), list) else [])
    ]

    return [genre for genre in genres if genre]


def _detail_fields(raw):
    """Genre, rating, credits and quality for one film, each empty when Jellyfin has none."""
    score = _number(raw.get("CommunityRating"))
    user_data = raw.get("UserData") if isinstance(raw.get("UserData"), dict) else {}

    return {
        "genres": _genres(raw)[:GENRE_LIMIT],
        "rating": _short_text(raw.get("OfficialRating"), RATING_MAX_CHARS),
        "score": round(score, 1) if score else None,
        "directors": _names(raw.get("People"), "Director", DIRECTOR_LIMIT),
        "cast": _names(raw.get("People"), "Actor", CAST_LIMIT),
        "quality": quality_badges(raw.get("MediaStreams")),
        "sound": sound_badges(raw.get("MediaStreams")),
        "favorite": bool(user_data.get("IsFavorite")),
    }


def _backdrop_urls(raw):
    """The addresses of a title's backdrops in Jellyfin's order (an episode shows its series'), or []."""
    if raw.get("Type") == "Episode":
        item_id, tags = raw.get("ParentBackdropItemId"), raw.get("ParentBackdropImageTags")
    else:
        item_id, tags = raw.get("Id"), raw.get("BackdropImageTags")

    item_id = clean_item_id(item_id)

    if not item_id or not isinstance(tags, list):
        return []

    return [
        f"{BACKDROP_ROUTE}{item_id}?" + urlparse.urlencode({"tag": str(tag), "index": index})
        for index, tag in enumerate(tags[:BACKDROP_LIMIT])
        if _TAG_RE.match(str(tag))
    ]


def map_resume_item(raw):
    """Reduce one Jellyfin item to the few fields the shelf shows."""
    if not isinstance(raw, dict):
        return None

    kind = str(raw.get("Type") or "")
    item_id = clean_item_id(raw.get("Id"))
    name = str(raw.get("Name") or "").strip()

    if not item_id or not name:
        return None

    release_year = None

    if kind == "Episode":
        image_id = clean_item_id(raw.get("SeriesId"))
        image_tag = str(raw.get("SeriesPrimaryImageTag") or "")
        title = str(raw.get("SeriesName") or "").strip() or name
        season = raw.get("ParentIndexNumber")
        episode = raw.get("IndexNumber")
        marker = (
            f"S{int(season)}E{int(episode)}"
            if _number(season) is not None and _number(episode) is not None
            else ""
        )
        subtitle = " · ".join(part for part in (marker, name) if part)
    else:
        image_id = item_id
        tags = raw.get("ImageTags")
        image_tag = str(
            tags.get("Primary") if isinstance(tags, dict) else ""
        )
        title = name
        year = _number(raw.get("ProductionYear"))
        subtitle = str(int(year)) if year else ""
        release_year = int(year) if year else None

    data = raw.get("UserData")
    data = data if isinstance(data, dict) else {}
    total = _number(raw.get("RunTimeTicks"))
    position = _number(data.get("PlaybackPositionTicks"))
    percent = _number(data.get("PlayedPercentage"))

    if percent is None and total and position is not None:
        percent = position / total * 100

    percent = max(0, min(100, int(round(percent or 0))))
    minutes_left = None
    runtime_minutes = int(total // TICKS_PER_MINUTE) if total else None

    if total and position is not None and total > position:
        minutes_left = int((total - position) // TICKS_PER_MINUTE)

    image_url = ""

    if image_id and _TAG_RE.match(image_tag):
        image_url = (
            f"{IMAGE_ROUTE}{image_id}?"
            + urlparse.urlencode({"tag": image_tag})
        )

    return {
        "id": item_id,
        "title": title,
        "subtitle": subtitle,
        "year": release_year,
        "overview": str(raw.get("Overview") or "").strip()[:OVERVIEW_MAX_CHARS],
        "percent": percent,
        "minutes_left": minutes_left,
        "runtime_minutes": runtime_minutes,
        "image": image_url,
        "backdrops": _backdrop_urls(raw),
        **_detail_fields(raw),
    }


class JellyfinShelf:
    def __init__(
        self,
        base_url,
        *,
        read_credentials=None,
        clock=time.monotonic,
        opener=None,
    ):
        self.base_url = normalize_base_url(base_url)
        self._read_credentials = read_credentials or _read_account
        self._clock = clock
        self._opener = opener or urlrequest.build_opener(_NoRedirect)
        self._state_lock = Lock()
        self._refresh_lock = Lock()
        self._token = ""
        self._user_id = ""
        self._cache = None
        self._cache_at = 0.0
        self._library = None
        self._library_at = 0.0
        self._library_lock = Lock()
        self._images = OrderedDict()
        self._backdrops = OrderedDict()
        self._last_reason = ""
        self._lists_held = ShelfLists(clock, CACHE_SECONDS, ShelfUnavailable)

    # -- Jellyfin transport -------------------------------------------------

    def _request(self, method, path, *, body=None, token="", max_bytes):
        authorization = f"MediaBrowser {_CLIENT}"

        if token:
            authorization += f', Token="{token}"'

        headers = {
            "Authorization": authorization,
            "Accept": "application/json, image/*",
            "User-Agent": "KotiBot/1.0",
        }
        data = None

        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"

        request = urlrequest.Request(
            self.base_url + path,
            data=data,
            headers=headers,
            method=method,
        )

        try:
            with self._opener.open(request, timeout=TIMEOUT_SECONDS) as response:
                payload = response.read(max_bytes + 1)
                content_type = str(
                    response.headers.get("Content-Type") or ""
                ).split(";")[0].strip().lower()
        except urlerror.HTTPError as exc:
            exc.close()
            reason = "unauthorized" if exc.code == 401 else "unavailable"
            raise ShelfUnavailable(reason) from None
        except (urlerror.URLError, OSError, ValueError):
            raise ShelfUnavailable("unavailable") from None

        if len(payload) > max_bytes:
            raise ShelfUnavailable("unavailable")

        return payload, content_type

    def _authenticate(self):
        try:
            username = self._read_credentials(USERNAME_CREDENTIAL)
            password = self._read_credentials(PASSWORD_CREDENTIAL)
        except (CredentialMissingError, RuntimeError):
            raise ShelfUnavailable("credentials_missing") from None

        if not username or not password:
            raise ShelfUnavailable("credentials_missing")

        payload, _ = self._request(
            "POST",
            "/Users/AuthenticateByName",
            body={"Username": username, "Pw": password},
            max_bytes=MAX_JSON_BYTES,
        )

        try:
            document = json.loads(payload.decode("utf-8"))
            token = str(document["AccessToken"])
            user_id = clean_item_id(document["User"]["Id"])
        except (ValueError, KeyError, TypeError, AttributeError):
            raise ShelfUnavailable("unavailable") from None

        if not token or not user_id:
            raise ShelfUnavailable("unavailable")

        with self._state_lock:
            self._token = token
            self._user_id = user_id

    def _session(self):
        with self._state_lock:
            return self._token, self._user_id

    def _authorized_get(self, build_path, max_bytes):
        """GET with the session token, signing in once more on a 401."""
        return self._authorized("GET", build_path, max_bytes)

    def _authorized(self, method, build_path, max_bytes, body=None):
        for attempt in (0, 1):
            token, user_id = self._session()

            if not token:
                self._authenticate()
                token, user_id = self._session()

            try:
                return self._request(
                    method,
                    build_path(user_id),
                    body=body,
                    token=token,
                    max_bytes=max_bytes,
                )
            except ShelfUnavailable as exc:
                if exc.reason != "unauthorized" or attempt:
                    raise

                with self._state_lock:
                    self._token = ""
                    self._user_id = ""

        raise ShelfUnavailable("unavailable")

    # -- shelf --------------------------------------------------------------

    def _fresh_cache(self):
        with self._state_lock:
            if (
                self._cache is not None
                and self._clock() - self._cache_at < CACHE_SECONDS
            ):
                return self._cache

        return None

    def _fetch_resume(self):
        query = urlparse.urlencode({
            "Limit": ITEM_LIMIT,
            "MediaTypes": "Video",
            "Fields": DETAIL_FIELDS,
            "EnableTotalRecordCount": "false",
        })
        payload, _ = self._authorized_get(
            lambda user_id: f"/Users/{user_id}/Items/Resume?{query}",
            MAX_JSON_BYTES,
        )

        try:
            items = json.loads(payload.decode("utf-8")).get("Items")
        except (ValueError, AttributeError):
            raise ShelfUnavailable("unavailable") from None

        if not isinstance(items, list):
            raise ShelfUnavailable("unavailable")

        mapped = [map_resume_item(item) for item in items]
        return {"available": True, "items": [m for m in mapped if m]}

    def _raw_items(self, extra, limit, endpoint="/Items", max_bytes=MAX_JSON_BYTES):
        """Jellyfin's own entries for films and series, at most `limit` of them."""
        def path(user_id):
            return endpoint.format(user=user_id) + "?" + urlparse.urlencode({
                "userId": user_id,
                "includeItemTypes": "Movie,Series",
                "recursive": "true",
                "limit": limit,
                "fields": "ProductionYear",
                "enableTotalRecordCount": "false",
                **extra,
            })

        payload, _ = self._authorized_get(path, max_bytes)

        try:
            items = json.loads(payload.decode("utf-8")).get("Items")
        except (ValueError, AttributeError):
            raise ShelfUnavailable("unavailable") from None

        if not isinstance(items, list):
            raise ShelfUnavailable("unavailable")

        return items[:limit]

    def _titles(self, extra, limit, endpoint="/Items", keep=None):
        """Films and series, newest or best match first, as the card shows them."""
        items = self._raw_items(extra, limit, endpoint)

        return [m for m in map(map_resume_item, filter(keep, items)) if m]

    def _library_entries(self):
        """Every film's and series' entry, read a page at a time."""
        entries = []

        for start in range(0, INDEX_LIMIT, LIBRARY_PAGE):
            page = self._raw_items(
                {
                    "sortBy": "SortName",
                    "sortOrder": "Ascending",
                    "fields": INDEX_FIELDS,
                    "startIndex": start,
                },
                LIBRARY_PAGE,
                max_bytes=MAX_LIBRARY_PAGE_BYTES,
            )
            entries += page

            if len(page) < LIBRARY_PAGE:
                break

        return entries

    def _memberships(self, kind, contents, keep=None):
        """{film id: names of the collections or playlists holding it}. What cannot be read is left out."""
        held = {}

        try:
            groups = self._raw_items(
                {"includeItemTypes": kind, "sortBy": "SortName"}, MEMBERSHIP_LIMIT
            )
        except ShelfUnavailable:
            return held

        for group in filter(keep, groups):
            if not isinstance(group, dict):
                continue

            group_id = clean_item_id(group.get("Id"))
            name = _short_text(group.get("Name"), NAME_MAX_CHARS)

            if not group_id or not name:
                continue

            endpoint, extra = contents(group_id)

            try:
                entries = self._raw_items(extra, LIBRARY_LIMIT, endpoint)
            except ShelfUnavailable:
                continue

            for entry in entries:
                film_id = clean_item_id(entry.get("Id")) if isinstance(entry, dict) else ""
                names = held.setdefault(film_id, [])

                if film_id and name not in names:
                    names.append(name)

        return held

    def _fetch_added(self):
        # If this cannot be read, Continue watching still shows.
        try:
            return self._titles({"sortBy": "DateCreated", "sortOrder": "Descending"}, ADDED_LIMIT)
        except ShelfUnavailable:
            return []

    def _list_titles(self, name):
        """One of the card's extra categories."""
        if name == "next":
            return self._titles({"fields": DETAIL_FIELDS}, ITEM_LIMIT, endpoint="/Shows/NextUp")

        if name == "fav":
            return self._titles(
                {"filters": "IsFavorite", "sortBy": "SortName", "fields": DETAIL_FIELDS}, ADDED_LIMIT
            )

        if name == "collections":
            return self._titles({"includeItemTypes": "BoxSet", "sortBy": "SortName"}, ADDED_LIMIT)

        # A music playlist belongs to Jukebox, not here.
        return self._titles(
            {"includeItemTypes": "Playlist", "sortBy": "SortName"}, ADDED_LIMIT,
            keep=lambda raw: isinstance(raw, dict) and raw.get("MediaType") != "Audio",
        )

    def card(self, lists=()):
        """Continue watching, with the extra categories asked for under `more`."""
        shelf = self.continue_watching()

        if not lists or not shelf.get("available"):
            return shelf

        return {**shelf, "more": {
            name: self._lists_held.get("shared", name, lambda name=name: self._list_titles(name))
            for name in lists}}

    def _index(self):
        """(titles, portraits): every film and series with what it can be searched and filtered by.

        Read on first use and kept for a few minutes. Raises ShelfUnavailable; a failure is not kept.
        """
        with self._library_lock:
            if self._library is not None and self._clock() - self._library_at < LIBRARY_CACHE_SECONDS:
                return self._library

            entries = self._library_entries()
            shelves = self._memberships(
                "BoxSet", lambda group_id: ("/Items", {"parentId": group_id})
            )
            # A music playlist belongs to Jukebox, not here.
            playlists = self._memberships(
                "Playlist",
                lambda group_id: ("/Playlists/%s/Items" % group_id, {}),
                keep=lambda raw: isinstance(raw, dict) and raw.get("MediaType") != "Audio",
            )
            titles = []
            people = {}

            for raw in entries:
                mapped = map_resume_item(raw)

                if mapped is None:
                    continue

                data = raw.get("UserData")
                title = {key: mapped[key] for key in TITLE_KEYS}
                # The filters count every genre; only the hero's line is cut short.
                title["genres"] = _genres(raw)
                title["unwatched"] = not (isinstance(data, dict) and data.get("Played"))
                title["shelves"] = shelves.get(title["id"], [])
                title["playlists"] = playlists.get(title["id"], [])
                people.update(_portraits(raw, title["directors"] + title["cast"]))
                names = _search_words(mapped["title"], raw.get("OriginalTitle"))
                words = names | _search_words(*_search_texts(raw), *title["shelves"], *title["playlists"])
                titles.append((str(raw.get("Type") or ""), title, names, words))

            self._library = (titles, people)
            self._library_at = self._clock()

            return self._library

    def movies(self):
        """Every film with what the Theater page filters by: year, genres, people, shelves and playlists.

        If Jellyfin cannot be read the page still shows Continue watching, so a failure is an
        "unavailable" answer, never an error.
        """
        if not self.base_url:
            return {"ok": True, "available": False, "reason": "not_configured", "items": []}

        try:
            titles, people = self._index()
        except ShelfUnavailable as exc:
            return {"ok": True, "available": False, "reason": exc.reason, "items": []}

        films = [title for kind, title, _, _ in titles if kind != "Series"][:LIBRARY_LIMIT]
        credited = {name for film in films for name in film["directors"] + film["cast"]}

        return {
            "ok": True,
            "available": True,
            "items": films,
            "people": {name: url for name, url in people.items() if name in credited},
        }

    def film(self, item_id):
        """One film with its details, for the Theater page's hero when a cover is picked.

        Returns None for an address that is not an item id or an item Jellyfin does not have.
        """
        clean = clean_item_id(item_id)

        if not clean:
            return None

        if not self.base_url:
            return {"ok": True, "available": False, "reason": "not_configured"}

        def path(user_id):
            return "/Items?" + urlparse.urlencode({
                "userId": user_id,
                "ids": clean,
                "fields": DETAIL_FIELDS,
                "enableTotalRecordCount": "false",
            })

        try:
            payload, _ = self._authorized_get(path, MAX_JSON_BYTES)
            items = json.loads(payload.decode("utf-8")).get("Items")
        except ShelfUnavailable:
            return {"ok": True, "available": False, "reason": "unavailable"}
        except (ValueError, AttributeError):
            return {"ok": True, "available": False, "reason": "unavailable"}

        mapped = map_resume_item(items[0]) if isinstance(items, list) and items else None

        if mapped is None:
            return None

        return {"ok": True, "available": True, "item": mapped}

    def search(self, query):
        """Films and series holding every typed word, as a whole word. Nothing typed is kept or logged.

        A word is looked for in the title, year, genres, overview, every credited person, studios,
        tags, shelves and playlists. Titles that match by name come first.
        """
        if not self.base_url:
            return {"ok": True, "available": False, "reason": "not_configured"}

        wanted = _query_words(" ".join(str(query or "").split())[:QUERY_MAX])

        if not wanted:
            return {"ok": True, "available": True, "items": []}

        try:
            titles, _ = self._index()
        except ShelfUnavailable:
            return {"ok": True, "available": False, "reason": "unavailable"}

        hits = [(not wanted <= names, title) for _, title, names, words in titles if wanted <= words]
        hits.sort(key=lambda hit: hit[0])

        return {"ok": True, "available": True, "items": [title for _, title in hits[:SEARCH_LIMIT]]}

    def _note_reason(self, reason):
        # Log only transitions, never details.
        if reason == self._last_reason:
            return

        self._last_reason = reason

        if reason:
            LOGGER.warning("Jellyfin shelf unavailable: %s", reason)
        else:
            LOGGER.info("Jellyfin shelf available again")

    def continue_watching(self):
        if not self.base_url:
            return {"available": False, "reason": "not_configured", "items": []}

        cached = self._fresh_cache()

        if cached is not None:
            return cached

        with self._refresh_lock:
            cached = self._fresh_cache()

            if cached is not None:
                return cached

            try:
                result = self._fetch_resume()
                result["added"] = self._fetch_added()
                self._note_reason("")
            except ShelfUnavailable as exc:
                result = {
                    "available": False,
                    "reason": exc.reason,
                    "items": [],
                }
                self._note_reason(exc.reason)

            with self._state_lock:
                self._cache = result
                self._cache_at = self._clock()

            return result

    def reset_progress(self, item_id):
        """Set one resume-list title back to the start (position 0).

        Jellyfin drops a title with no position from Continue watching, so
        this is both Restart and Remove. Only titles that are in the current
        resume list can be changed, and only this account's own watch data is
        written. Returns "ok", "not_found" or "unavailable".
        """
        item_id = clean_item_id(item_id)

        if not self.base_url or not item_id:
            return "not_found"

        shelf = self.continue_watching()

        if not shelf.get("available"):
            return "unavailable"

        if item_id not in {item["id"] for item in shelf["items"]}:
            return "not_found"

        try:
            self._authorized(
                "POST",
                lambda user_id: (
                    f"/UserItems/{item_id}/UserData?"
                    + urlparse.urlencode({"userId": user_id})
                ),
                MAX_JSON_BYTES,
                body={"PlaybackPositionTicks": 0},
            )
        except ShelfUnavailable:
            return "unavailable"

        with self._state_lock:
            self._cache = None

        return "ok"

    def image(self, item_id, tag):
        """Return ``(bytes, content_type)`` for one poster, or None."""
        return self._proxied_image(
            item_id, tag, "Primary", IMAGE_MAX_WIDTH, MAX_IMAGE_BYTES, self._images, IMAGE_CACHE_ENTRIES
        )

    def backdrop(self, item_id, tag, index=0):
        """Return ``(bytes, content_type)`` for one of a title's backdrops, or None."""
        if not isinstance(index, int) or not 0 <= index < BACKDROP_LIMIT:
            return None

        return self._proxied_image(
            item_id, tag, f"Backdrop/{index}", BACKDROP_MAX_WIDTH, MAX_BACKDROP_BYTES, self._backdrops,
            BACKDROP_CACHE_ENTRIES,
        )

    def _proxied_image(self, item_id, tag, kind, width, max_bytes, cache, entries):
        item_id = clean_item_id(item_id)
        tag = str(tag or "")

        if not self.base_url or not item_id or not _TAG_RE.match(tag):
            return None

        key = (item_id, tag, kind)

        with self._state_lock:
            hit = cache.get(key)

            if hit is not None:
                cache.move_to_end(key)
                return hit

        query = urlparse.urlencode({
            "maxWidth": width,
            "quality": 80,
            "tag": tag,
        })

        try:
            payload, content_type = self._authorized_get(
                lambda _user_id: f"/Items/{item_id}/Images/{kind}?{query}",
                max_bytes,
            )
        except ShelfUnavailable:
            return None

        if content_type not in ALLOWED_IMAGE_TYPES or not payload:
            return None

        with self._state_lock:
            cache[key] = (payload, content_type)
            cache.move_to_end(key)

            while len(cache) > entries:
                cache.popitem(last=False)

        return payload, content_type


def _read_account(credential_name):
    return read_text_credential(credential_name, required=True)


def register_jellyfin_shelf_routes(app, context=None):
    context = context or {}
    base_url = normalize_base_url(os.environ.get(URL_ENVIRONMENT, ""))

    if os.environ.get(URL_ENVIRONMENT, "").strip() and not base_url:
        LOGGER.warning(
            "%s is not a plain http(s) address; the Jellyfin shelf is off",
            URL_ENVIRONMENT,
        )

    shelf = context.get("shelf") or JellyfinShelf(base_url)
    app.config["KOTIBOT_JELLYFIN_SHELF"] = shelf

    @app.route("/api/shelves/jellyfin/continue", methods=["GET"])
    def api_jellyfin_continue():
        return jsonify(shelf.card(wanted_lists(request.args.get("lists"), EXTRA_LISTS)))

    @app.route("/api/shelves/jellyfin/movies", methods=["GET"])
    def api_jellyfin_movies():
        return jsonify(shelf.movies())

    @app.route("/api/shelves/jellyfin/movie/<item_id>", methods=["GET"])
    def api_jellyfin_movie(item_id):
        found = shelf.film(item_id)

        if found is None:
            return jsonify({"ok": False, "error": "not_found"}), 404

        return jsonify(found)

    @app.route("/api/shelves/jellyfin/search", methods=["GET"])
    def api_jellyfin_search():
        response = jsonify(shelf.search(request.args.get("q", "")))
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.route(PROGRESS_ROUTE + "<item_id>/reset", methods=["POST"])
    def api_jellyfin_progress_reset(item_id):
        outcome = shelf.reset_progress(item_id)

        if outcome == "ok":
            return jsonify({"ok": True})

        if outcome == "not_found":
            return jsonify({"ok": False, "error": "not_found"}), 404

        return jsonify({"ok": False, "error": "unavailable"}), 502

    @app.route(IMAGE_ROUTE + "<item_id>", methods=["GET"])
    def api_jellyfin_image(item_id):
        found = shelf.image(item_id, request.args.get("tag", ""))

        if found is None:
            return jsonify({"ok": False, "error": "not_found"}), 404

        payload, content_type = found
        return Response(payload, mimetype=content_type)

    @app.route(BACKDROP_ROUTE + "<item_id>", methods=["GET"])
    def api_jellyfin_backdrop(item_id):
        found = shelf.backdrop(
            item_id, request.args.get("tag", ""), request.args.get("index", 0, type=int)
        )

        if found is None:
            return jsonify({"ok": False, "error": "not_found"}), 404

        payload, content_type = found
        return Response(payload, mimetype=content_type)
