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
