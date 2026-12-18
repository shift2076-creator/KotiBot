import importlib.util
import re
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def _generator():
    spec = importlib.util.spec_from_file_location("logo_tile", ROOT / "tools" / "logo_tile.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class BackgroundTileTests(unittest.TestCase):
    def test_the_committed_tile_is_what_the_generator_writes(self):
        committed = (ROOT / "static/img/KotiBot-tile.svg").read_text(encoding="utf-8")
        self.assertEqual(committed, _generator().tile_svg())
        ET.fromstring(committed)

    def test_the_theater_tile_is_what_the_generator_writes(self):
        committed = (ROOT / "static/img/KotiBot-theater-tile.svg").read_text(encoding="utf-8")
        self.assertEqual(committed, _generator().theater_tile_svg())
        ET.fromstring(committed)

    def test_the_theater_tile_keeps_every_place_and_tilt_of_the_logo_tile(self):
        where = lambda name: re.findall(r'<use [^>]*translate\(([-\d.]+ [-\d.]+)\) rotate\(([-\d.]+)\)',
                                        (ROOT / "static/img" / name).read_text(encoding="utf-8"))
        self.assertEqual(where("KotiBot-theater-tile.svg"), where("KotiBot-tile.svg"))
        self.assertEqual(len(where("KotiBot-tile.svg")), 68)

    def test_the_theater_page_changes_only_the_pictures_of_the_background(self):
        css = (ROOT / "static/css/style.css").read_text(encoding="utf-8")
        rule = css[css.index("body[data-theater-open]::before {"):]
        rule = rule[:rule.index("}")]
        self.assertIn('mask-image: url("/static/img/KotiBot-theater-tile.svg");', rule)
        for kept in ("background-color", "mask-size", "mask-position", "mask-repeat"):
            self.assertNotIn(kept, rule)

    def test_the_page_masks_with_the_tile_at_its_own_size(self):
        tile = _generator()
        edge = tile.BLOCK * tile.CELL
        css = (ROOT / "static/css/style.css").read_text(encoding="utf-8")
        rule = css[css.index("body::before {"):]
        rule = rule[:rule.index("}")]
        self.assertIn('mask-image: url("/static/img/KotiBot-tile.svg");', rule)
        self.assertIn(f"mask-size: {edge}px {edge}px;", rule)

    def test_the_logo_is_one_step_darker_than_the_page_and_behind_it(self):
        css = (ROOT / "static/css/style.css").read_text(encoding="utf-8")
        rule = css[css.index("body::before {"):]
        rule = rule[:rule.index("}")]
        self.assertIn("z-index: -1;", rule)
        self.assertIn("background-color: hsl(from var(--page-bg) h s calc(l - 1.5));", rule)
        for theme in (ROOT / "static/css").rglob("*.css"):
            self.assertNotIn("--body-overlay-bg", theme.read_text(encoding="utf-8"), theme.name)


if __name__ == "__main__":
    unittest.main()
