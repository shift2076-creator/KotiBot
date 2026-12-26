"""Colour choices of 2026-12-26: dull colours at 15% Munsell chroma, secondary teal at 50%,
document icons and Library's green at 75%."""

import pathlib
import unittest

CSS = pathlib.Path(__file__).resolve().parents[3] / "static" / "css"


def css(name):
    return (CSS / name).read_text(encoding="utf-8")


class MunsellColourTests(unittest.TestCase):
    def test_secondary_is_muted_teal(self):
        self.assertIn("--crumb: var(--secondary);", css("style.css"))
        self.assertIn("--secondary: #89bebd;", css("theme-dark.css"))
        self.assertIn("--secondary: #4f7776;", css("theme-light.css"))
        self.assertNotIn("var(--green-2)", css("themes/light.css"))

    def test_document_icons_are_not_full_chroma(self):
        style = css("style.css")
        for old in ("hsl(0 75% 45%)", "--paper-red: var(--red-5)", "--paper-green: var(--green-5)"):
            self.assertNotIn(old, style)

    def test_library_green_is_muted_on_card_and_tile(self):
        style = css("style.css")
        self.assertIn("--ui-icon-circle-bg: #46a23a;", style)
        self.assertIn('.aside-link[data-aside="library"] { --aside-circle-bg: #5aca4c;', style)

    def test_bands_and_tiles_use_the_dull_literals(self):
        self.assertNotIn("h 17% 27%", css("style.css"))


if __name__ == "__main__":
    unittest.main()
