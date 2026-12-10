"""Dashboard themes: one .css file each in static/css/themes."""

import logging
import re
from pathlib import Path

THEME_DIR = Path(__file__).resolve().parent.parent / 'static' / 'css' / 'themes'

_ID = re.compile(r'[a-z0-9][a-z0-9-]{0,39}')


def _header(source, key):
    found = re.search(rf'^\s*\*\s*{key}:[ \t]*(.+?)\s*$', source, re.MULTILINE)
    return found.group(1) if found else ''


def load_dashboard_themes(theme_dir=THEME_DIR):
    """Return [{id, name, base}] for every usable theme file, in menu order."""
    themes = []

    for path in Path(theme_dir).glob('*.css'):
        theme_id = path.stem
        try:
            source = path.read_text(encoding='utf-8')
        except (OSError, UnicodeError):
            source = ''

        base = _header(source, 'base').lower()

        if (not _ID.fullmatch(theme_id) or base not in ('dark', 'light')
                or f'data-shade="{theme_id}"' not in source):
            logging.getLogger(__name__).warning(
                'Theme file ignored: %s needs a lowercase name, "base: dark" or "base: light" '
                'and selectors that use the file name', path.name
            )
            continue

        order = _header(source, 'order')
        themes.append((
            int(order) if order.isdecimal() else 1000,
            theme_id,
            {'id': theme_id, 'name': _header(source, 'name')[:40] or theme_id, 'base': base},
        ))

    return [theme for _order, _id, theme in sorted(themes, key=lambda item: item[:2])]
