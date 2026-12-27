"""The Music page: every album in this person's library, one album's details, and whole-word search.

It reads Navidrome as the signed-in person (jukebox_shelf.py), so favourites, play counts and which libraries are seen
are that person's own. The search reads words the way the film search does (jellyfin_shelf.py): whole words only,
without case, accents or apostrophes. Re-check the Navidrome calls when it is upgraded (read against 0.64.2).
"""

from __future__ import annotations

from collections import OrderedDict
import json
from threading import Lock
from urllib import parse as urlparse

from subsystems.media.arcade_shelf import _text
from subsystems.media.calibre_shelf import Unavailable
from subsystems.media.jellyfin_shelf import _query_words, _search_words
from subsystems.media.jukebox_shelf import (
    _ID, _link, _played_at, COVER_ROUTE, PRESENT, QUERY_MAX, TITLE_MAX)


CACHE_SECONDS = 5 * 60
ALBUM_PAGE = 300
SONG_PAGE = 500
MAX_PAGE_BYTES = 8 * 1024 * 1024
MAX_ALBUMS = 6000
MAX_SONGS = 60000
MAX_PLAYLISTS = 100
NEWEST = 40
SEARCH_LIMIT = 200
ARTISTS_MAX = 20
GENRES_MAX = 8
TRACKS_SHOWN = 40
MAX_ACCOUNTS = 16


def _number(value):
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0 else 0


def _names(values, limit):
    """Distinct names, in order, from text or from Navidrome's {id, name} entries."""
    found = []

    for value in values:
        name = _text(value.get("name") if isinstance(value, dict) else value, TITLE_MAX)

        if name and name not in found:
            found.append(name)

    return found[:limit]


def _participants(album):
    """(name, id) of the album's artists: the album artist first, then the artists on its songs."""
    people = album.get("participants") if isinstance(album.get("participants"), dict) else {}
    found = [(album.get("albumArtist"), album.get("albumArtistId"))]

    for role in ("albumartist", "artist"):
        for person in people.get(role) if isinstance(people.get(role), list) else []:
            if isinstance(person, dict):
                found.append((person.get("name"), person.get("id")))

    return found


def album_entry(album):
    """One album as the page shows it, with the words it can be found by, or None when it is unusable or gone."""
    if not isinstance(album, dict) or album.get("missing"):
        return None

    album_id = str(album.get("id") or "")
    title = _text(album.get("name"), TITLE_MAX)

    if not _ID.fullmatch(album_id) or not title:
        return None

    artist = _text(album.get("albumArtist") or album.get("artist"), TITLE_MAX)
    people = _participants(album)
    genres = _names(album.get("genres") if isinstance(album.get("genres"), list) else [album.get("genre")], GENRES_MAX)
    year = int(_number(album.get("maxYear")))

    return {
        "item": {
            "id": album_id, "title": title, "subtitle": artist, "year": year or "",
            "image": f"{COVER_ROUTE}{album_id}", "genres": genres,
            "favorite": bool(album.get("starred")), "unwatched": not _number(album.get("playCount")),
            "artists": _names((name for name, _ in people), ARTISTS_MAX),
            "runtime_minutes": int(_number(album.get("duration")) // 60), "tracks": int(_number(album.get("songCount"))),
            "playlists": [],
        },
        "added": _played_at(album.get("createdAt")),
        "people": [(_text(name, TITLE_MAX), str(person_id or "")) for name, person_id in people],
    }


def album_details(item, songs):
    """The page's large view of one album: its tracks in order, and how they are stored."""
    songs = [song for song in songs if isinstance(song, dict) and not song.get("missing")]
    songs.sort(key=lambda song: (_number(song.get("discNumber")), _number(song.get("trackNumber"))))
    titles = [title for title in (_text(song.get("title"), TITLE_MAX) for song in songs[:TRACKS_SHOWN]) if title]
    formats = _names((str(song.get("suffix") or "").upper() for song in songs), 3)
    rates = [_number(song.get("bitRate")) for song in songs if _number(song.get("bitRate"))]
    quality = formats + ([f"{int(sum(rates) / len(rates))} kbps"] if rates else [])
    overview = " \u00b7 ".join(f"{number}. {title}" for number, title in enumerate(titles, 1))

    return {**item, "overview": overview, "quality": quality, "path": _link(item["id"])}


class JukeboxLibrary:
    def __init__(self, shelf):
        self.shelf = shelf
        self._lock = Lock()
        self._indexes = OrderedDict()
        self._building = {}

    def _call(self, account, key, work):
        """``work(session)``, signing in again once when the session has ended."""
        for attempt in (0, 1):
            session = self.shelf._session(account, key, fresh=bool(attempt))

            try:
                return work(session)
            except Unavailable as problem:
                with self.shelf._lock:
                    self.shelf._sessions.pop(key, None)

                if problem.reason != "session" or attempt:
                    raise

        raise Unavailable("session")

    def _get(self, session, path, params):
        status, _, body = self.shelf._web._send(
            f"{path}?{urlparse.urlencode(params)}", max_bytes=MAX_PAGE_BYTES,
            headers={"x-nd-authorization": f"Bearer {session['token']}"})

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

    def _all(self, session, path, params, page, most):
        rows = []

        while len(rows) < most:
            found = self._get(session, path, {**params, "_start": len(rows), "_end": len(rows) + page})
            rows.extend(found)

            if len(found) < page:
                break

        return rows[:most]

    def _read(self, session):
        """Every album, the words of its songs, and the playlists it is on."""
        albums = {}

        for raw in self._all(session, "/api/album",
                             {"_sort": "name", "_order": "ASC", "_filters": PRESENT}, ALBUM_PAGE, MAX_ALBUMS):
            entry = album_entry(raw)

            if entry:
                albums[entry["item"]["id"]] = entry

        songs = {}
        album_of = {}

        for song in self._all(session, "/api/song",
                              {"_sort": "title", "_order": "ASC", "_filters": PRESENT}, SONG_PAGE, MAX_SONGS):
            if isinstance(song, dict) and song.get("albumId") in albums:
                songs.setdefault(song["albumId"], []).append(f"{song.get('title') or ''} {song.get('artist') or ''}")
                album_of[str(song.get("id") or "")] = song["albumId"]

        playlists = self._get(session, "/api/playlist",
                              {"_start": 0, "_end": MAX_PLAYLISTS, "_sort": "name", "_order": "ASC"})

        for playlist in playlists:
            playlist = playlist if isinstance(playlist, dict) else {}
            playlist_id = str(playlist.get("id") or "")
            name = _text(playlist.get("name"), TITLE_MAX)

            if not _ID.fullmatch(playlist_id) or not name:
                continue

            try:
                tracks = self._get(session, f"/api/playlist/{playlist_id}/tracks", {"_start": 0, "_end": SONG_PAGE})
            except Unavailable as problem:
                if problem.reason == "session":
                    raise

                continue

            for track in tracks:
                track = track if isinstance(track, dict) else {}
                entry = albums.get(track.get("albumId") or album_of.get(str(track.get("mediaFileId") or "")))

                if entry and name not in entry["item"]["playlists"]:
                    entry["item"]["playlists"].append(name)

        for album_id, entry in albums.items():
            item = entry["item"]
            entry["title_words"] = set(_search_words(item["title"]))
            entry["words"] = entry["title_words"] | set(_search_words(" ".join(
                [item["subtitle"], str(item["year"]), *item["artists"], *item["genres"], *item["playlists"],
                 *songs.get(album_id, [])])))

        return albums

    def _index(self, email):
        """This person's albums, read at most once in CACHE_SECONDS; None with no Music sign-in."""
        account = self.shelf.account_for(email)

        if not account:
            return None

        key = self.shelf._key(account)

        with self._lock:
            building = self._building.setdefault(key, Lock())

        # One read of the library at a time per person; the others wait for its answer.
        with building:
            with self._lock:
                hit = self._indexes.get(key)

            if not hit or self.shelf._clock() - hit[0] >= CACHE_SECONDS:
                albums = self._call(account, key, self._read)
                people = {}

                for entry in albums.values():
                    for name, person_id in entry["people"]:
                        if name and _ID.fullmatch(person_id) and _ID.fullmatch(f"ar-{person_id}"):
                            people.setdefault(name, f"ar-{person_id}")

                hit = (self.shelf._clock(), albums, people)

                with self._lock:
                    self._indexes[key] = hit

                    while len(self._indexes) > MAX_ACCOUNTS:
                        self._indexes.popitem(last=False)

                # Their covers and artist pictures may be fetched from now on.
                self.shelf.allow_covers(key, [*albums, *people.values()])

        return {"account": account, "key": key, "albums": hit[1], "people": hit[2]}

    def _answer(self, work):
        try:
            return work()
        except Unavailable as problem:
            self.shelf._note(problem.reason)

            return {"ok": True, "available": False, "reason": "unavailable"}

    def albums(self, email):
        def work():
            index = self._index(email)

            if not index:
                return {"ok": True, "available": False}

            entries = list(index["albums"].values())
            newest = sorted(entries, key=lambda entry: entry["added"], reverse=True)[:NEWEST]

            return {
                "ok": True, "available": True, "items": [entry["item"] for entry in entries],
                "added": [entry["item"] for entry in newest],
                "people": {name: f"{COVER_ROUTE}{art}" for name, art in index["people"].items()},
            }

        return self._answer(work)

    def album(self, email, album_id):
        def work():
            index = self._index(email)
            entry = index and index["albums"].get(str(album_id))

            if not entry:
                return {"ok": True, "available": False}

            songs = self._call(index["account"], index["key"], lambda session: self._get(
                session, "/api/song", {"_start": 0, "_end": SONG_PAGE, "_sort": "album", "_order": "ASC",
                                       "album_id": entry["item"]["id"]}))

            return {"ok": True, "available": True, "item": album_details(entry["item"], songs)}

        return self._answer(work)

    def search(self, email, query):
        """Albums holding every typed word, those with them in the title first. Nothing typed is kept or logged."""
        def work():
            if not self.shelf.account_for(email):
                return {"ok": True, "available": False}

            wanted = set(_query_words(_text(query, QUERY_MAX)))

            if not wanted:
                return {"ok": True, "available": True, "items": []}

            found = [entry for entry in self._index(email)["albums"].values() if wanted <= entry["words"]]
            found.sort(key=lambda entry: not wanted <= entry["title_words"])

            return {"ok": True, "available": True, "items": [
                # The Jukebox card's search shows the same answer, so each carries what its tiles need too.
                {**entry["item"], "kind": "album", "albumId": entry["item"]["id"],
                 "cover": entry["item"]["image"], "path": _link(entry["item"]["id"])}
                for entry in found[:SEARCH_LIMIT]]}

        return self._answer(work)
