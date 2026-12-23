"""What each person shows on Home: which cards, which parts of the media cards, how many rows, weather words and zones.

Only choices that differ from the default are stored, so an account that never opens the page keeps nothing.
"""

CARDS = ("smarthome", "documents", "feed", "arcade", "jukebox", "library", "photos", "steam", "theater")
# Steam has only the "now" part, so it has no "added" rows below.
MEDIA = ("arcade", "jukebox", "library", "photos", "steam", "theater")
ROWS = ("arcade_added", "jukebox_added", "library_added", "photos_added", "theater_added")
MAX_ROWS = 5
# The Feed card shows one of these many rows to a page.
FEED_ROWS = (3, 6, 9, 12)
MAX_ZONES = 50
MAX_ZONE_NAME = 80
# Zones and devices pinned to the Smart Home card, as "zone:<name>" or "device:<id>".
MAX_PINS = 100
MAX_PIN = 200
# part -> (stored list, the cards it applies to)
SHOWN = {"card": ("hidden", CARDS), "now": ("now_off", MEDIA), "added": ("added_off", MEDIA)}


def public_prefs(saved):
    """The full set of choices, from whatever is stored. Anything unknown or malformed reads as the default."""
    saved = saved if isinstance(saved, dict) else {}
    rows = saved.get("rows") if isinstance(saved.get("rows"), dict) else {}
    prefs = {}

    for key, cards in SHOWN.values():
        names = saved.get(key) if isinstance(saved.get(key), list) else []
        prefs[key] = [card for card in cards if card in names]

    prefs["rows"] = {
        name: rows[name] if type(rows.get(name)) is int and 1 <= rows[name] <= MAX_ROWS else 1
        for name in ROWS
    }

    # Documents has no default count: unset, the card picks two rows, or three when narrow.
    if type(rows.get("documents")) is int and 1 <= rows["documents"] <= MAX_ROWS:
        prefs["rows"]["documents"] = rows["documents"]

    # Feed has no stored default either: unset, the card shows six rows.
    if type(rows.get("feed")) is int and rows["feed"] in FEED_ROWS:
        prefs["rows"]["feed"] = rows["feed"]

    # The Weather card reads in exact figures unless this person chose words.
    prefs["fuzzy"] = saved.get("fuzzy") is True

    # Every room shows on the Weather card unless this person turned it off, by the name the card shows.
    prefs["zones_off"] = clean_zones(saved.get("zones_off"))
    prefs["pins"] = clean_pins(saved.get("pins"))

    return prefs


def clean_zones(names):
    """The zone names in a list, once each, in order. Anything else reads as none."""
    if not isinstance(names, list):
        return []

    clean = []

    for name in names:
        if isinstance(name, str) and name.strip() and len(name.strip()) <= MAX_ZONE_NAME and name.strip() not in clean:
            clean.append(name.strip())

    return clean[:MAX_ZONES]


def clean_pins(keys):
    """The pinned zones and devices in a list, once each, in order. Anything else reads as none."""
    clean = []

    for key in keys if isinstance(keys, list) else []:
        if _pin(key) and key not in clean:
            clean.append(key)

    return clean[:MAX_PINS]


def _pin(key):
    if not isinstance(key, str) or len(key) > MAX_PIN:
        return False

    kind, _, name = key.partition(":")

    return kind in ("zone", "device") and bool(name.strip())


def changed_prefs(saved, card, part, value):
    """The choices after one change.

    part is "card", "now" or "added" (true shows it), or "now_rows"/"added_rows" for a section with rows:
    0 hides it and keeps its row count, 1 to 5 shows it with that many rows. The Documents card takes part
    "rows", 1 to 5, and the Feed card takes part "rows", 3, 6, 9 or 12.
    """
    prefs = public_prefs(saved)
    card = str(card or "")
    part = str(part or "")

    if card == "documents" and part == "rows":
        if type(value) is not int or not 1 <= value <= MAX_ROWS:
            raise ValueError("unknown dashboard setting")

        prefs["rows"]["documents"] = value
    elif card == "feed" and part == "rows":
        if type(value) is not int or value not in FEED_ROWS:
            raise ValueError("unknown dashboard setting")

        prefs["rows"]["feed"] = value
    elif card == "weather" and part == "fuzzy":
        if type(value) is not bool:
            raise ValueError("unknown dashboard setting")

        prefs["fuzzy"] = value
    elif card == "weather" and part == "zones_off":
        if not isinstance(value, list) or len(value) > MAX_ZONES or not all(
            isinstance(name, str) and len(name.strip()) <= MAX_ZONE_NAME for name in value
        ):
            raise ValueError("unknown dashboard setting")

        prefs["zones_off"] = clean_zones(value)
    elif card == "smarthome" and part == "pins":
        if not isinstance(value, list) or len(value) > MAX_PINS or not all(_pin(key) for key in value):
            raise ValueError("unknown dashboard setting")

        prefs["pins"] = clean_pins(value)
    elif part in SHOWN:
        key, cards = SHOWN[part]

        if card not in cards or type(value) is not bool:
            raise ValueError("unknown dashboard setting")

        off = set(prefs[key])
        off.discard(card) if value else off.add(card)
        prefs[key] = [name for name in cards if name in off]
    else:
        name = f"{card}_{part[:-len('_rows')]}" if part.endswith("_rows") else ""

        if name not in ROWS or type(value) is not int or not 0 <= value <= MAX_ROWS:
            raise ValueError("unknown dashboard setting")

        if value:
            prefs["rows"][name] = value

        prefs = changed_prefs(stored_prefs(prefs), card, part[:-len("_rows")], value > 0)

    return prefs


def stored_prefs(prefs):
    """Only what differs from the default."""
    saved = {key: prefs[key] for key, _ in SHOWN.values() if prefs[key]}
    rows = {name: count for name, count in prefs["rows"].items() if count != 1 or name in ("documents", "feed")}

    if rows:
        saved["rows"] = rows

    if prefs["fuzzy"]:
        saved["fuzzy"] = True

    if prefs["zones_off"]:
        saved["zones_off"] = prefs["zones_off"]

    if prefs["pins"]:
        saved["pins"] = prefs["pins"]

    return saved
