"""Where each person put the cards on a page. Page-independent: a page picks its own id and card ids.

Stored on the account as {page: {orientation: {"hidden": [ids], "columns": {"2": [[ids], [ids]]}}}}.
Landscape keeps one arrangement for three-column devices and one for two-column devices; both share its
hidden cards. Portrait is one column with its own hidden cards.
"""

import re

ORIENTATIONS = {"landscape": (2, 3), "portrait": (1,)}
PAGE_ID = re.compile(r"[a-z][a-z0-9-]{0,31}")
MAX_PAGES = 12
MAX_CARDS = 100
MAX_ID = 100


def _ids(value, seen):
    """A list of card ids, none empty, too long or already placed."""
    if not isinstance(value, list):
        raise ValueError("unknown layout")

    for card in value:
        if not isinstance(card, str) or not 0 < len(card) <= MAX_ID or card in seen or len(seen) >= MAX_CARDS:
            raise ValueError("unknown layout")

        seen.add(card)

    return list(value)


def _arrangement(count, cols, hidden):
    """One checked arrangement of `count` columns."""
    seen = set()
    hidden = _ids(hidden, seen)

    if not isinstance(cols, list) or len(cols) != count:
        raise ValueError("unknown layout")

    return [_ids(column, seen) for column in cols], hidden


def public_layouts(saved):
    """The stored layouts. Anything unknown or malformed is left out, so the page uses its default."""
    layouts = {}

    for page, views in (saved.items() if isinstance(saved, dict) else ()):
        if not PAGE_ID.fullmatch(str(page)) or not isinstance(views, dict):
            continue

        for orientation, counts in ORIENTATIONS.items():
            view = views.get(orientation)

            if not isinstance(view, dict):
                continue

            try:
                hidden = _ids(view.get("hidden"), set())
            except ValueError:
                continue

            columns = {}

            for count in counts:
                stored = view.get("columns")
                cols = stored.get(str(count)) if isinstance(stored, dict) else None

                try:
                    columns[str(count)] = _arrangement(count, cols, [])[0]
                except ValueError:
                    pass

            layouts.setdefault(page, {})[orientation] = {"hidden": hidden, "columns": columns}

    return layouts


def changed_layouts(saved, page, orientation, count, cols, hidden):
    """The layouts after one arrangement is saved. Raises ValueError for anything out of shape."""
    layouts = public_layouts(saved)

    if (not isinstance(page, str) or not PAGE_ID.fullmatch(page)
            or not isinstance(orientation, str) or orientation not in ORIENTATIONS
            or type(count) is not int or count not in ORIENTATIONS[orientation]
            or (page not in layouts and len(layouts) >= MAX_PAGES)):
        raise ValueError("unknown layout")

    cols, hidden = _arrangement(count, cols, hidden)
    view = layouts.setdefault(page, {}).setdefault(orientation, {"hidden": [], "columns": {}})
    view["hidden"] = hidden
    view["columns"][str(count)] = cols

    return layouts
