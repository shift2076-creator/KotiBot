import importlib.util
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

    def test_the_page_masks_with_the_tile_at_its_own_size(self):
        tile = _generator()
        edge = tile.BLOCK * tile.CELL
        css = (ROOT / "static/css/style.css").read_text(encoding="utf-8")
        rule = css[css.index("body::before {"):]
        rule = rule[:rule.index("}")]
        self.assertIn('mask-image: url("/static/img/KotiBot-tile.svg");', rule)
        self.assertIn(f"mask-size: {edge}px {edge}px;", rule)

    def test_each_theme_sets_its_own_logo_colour(self):
        for theme in ("black", "dark", "subdued", "light"):
            css = (ROOT / f"static/css/themes/{theme}.css").read_text(encoding="utf-8")
            self.assertRegex(css, r"--body-overlay-bg: hsl\(180 \d+% \d+% / [\d.]+%\);", theme)


if __name__ == "__main__":
    unittest.main()
