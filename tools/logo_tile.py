#!/usr/bin/env python3
"""Write static/img/KotiBot-tile.svg, the repeating page watermark, from static/img/KotiBot.svg.

Run after changing the logo or a number below. body::before in static/css/style.css must match
BLOCK * (SIZE + PADDING) for mask-size. The numbers are the owner's (tiling sliders, 2026-12-12).
"""

import re
from pathlib import Path

SIZE, PADDING = 124, 16          # px
SIZE_VARIATION = 0.25            # up to this share larger or smaller
TILT_VARIATION = 20              # degrees either way
ROW_SHIFT = 3                    # sixths of a cell per row (3 = half)
SEED = 1
BLOCK = 6                        # cells each way before the pattern repeats

CELL = SIZE + PADDING
IMG = Path(__file__).resolve().parents[1] / "static" / "img"


def _rnd(column, row, channel):
    """A repeatable value from -1 to 1, the same as the slider preview's."""
    mask = 0xFFFFFFFF
    h = ((column + 1) * 374761393 ^ (row + 1) * 668265263
         ^ (channel + 1) * 2246822519 ^ SEED * 3266489917) & mask
    h = ((h ^ (h >> 13)) * 1274126177) & mask
    return (h ^ (h >> 16)) / 4294967296 * 2 - 1


def tile_svg():
    path = re.search(r'\sd="([^"]+)"', (IMG / "KotiBot.svg").read_text(encoding="utf-8")).group(1)
    edge = BLOCK * CELL
    reach = SIZE * (1 + SIZE_VARIATION)  # further than any tilted logo extends from its centre
    uses = []

    for row in range(-1, BLOCK + 1):
        for column in range(-BLOCK, 2 * BLOCK):
            x = (column + row * ROW_SHIFT / BLOCK) * CELL + CELL / 2
            y = row * CELL + CELL / 2
            if not (-reach < x < edge + reach and -reach < y < edge + reach):
                continue
            # The same logo comes round again one block along, and one block down (shifted by the rows).
            i, j = (column + row // BLOCK * ROW_SHIFT) % BLOCK, row % BLOCK
            scale = SIZE * (1 + _rnd(i, j, 2) * SIZE_VARIATION) / 1024
            tilt = _rnd(i, j, 3) * TILT_VARIATION
            uses.append(f'<use href="#logo" transform="translate({x:g} {y:g}) rotate({tilt:.2f}) '
                        f'scale({scale:.5f}) translate(-512 -512)"/>')

    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {edge} {edge}" '
            f'width="{edge}" height="{edge}">\n'
            f'<defs><path id="logo" fill-rule="evenodd" d="{path}"/></defs>\n'
            + "\n".join(uses) + "\n</svg>\n")


if __name__ == "__main__":
    (IMG / "KotiBot-tile.svg").write_text(tile_svg(), encoding="utf-8")
