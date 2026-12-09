import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
CSS = (ROOT / "static/css/style.css").read_text(encoding="utf-8")
PALETTES = {
    "teal": "78DCDC 4BC6C6 2AB3B3 0CA2A2 007D7D",
    "red": "FF8B8B FF6060 FF3D3D FF1313 D00000",
    "green": "81ED81 56E356 34D934 0FD00F 00A700",
    "orange": "FFBF8B FFA860 FF953D FF7E13 D05E00",
    "purple": "BEB3FF AA97FF 9B82FE 8E72F2 6F58C0",
}
MODES = {
    "day": ("var(--primary-1)", "var(--sun-3)"),
    "evening": ("var(--primary-3)", "var(--sun-2)"),
    "night": ("var(--primary-5)", "#fff"),
    "away": ("var(--away-circle)", "var(--away-icon)"),
}


class HomeTetradTests(unittest.TestCase):
    def test_scenes_and_security_modes_take_the_primary_and_its_partners(self):
        for mode, (circle, icon) in MODES.items():
            body = re.search(r'\[data-mode="%s"\] \{([^{}]*)\}' % mode, CSS).group(1)
            self.assertIn("--dashboard-home-mode-circle-bg: %s;" % circle, body, mode)
            self.assertIn("--dashboard-home-mode-icon-active: %s;" % icon, body, mode)

    def test_the_old_cyan_circle_is_gone(self):
        self.assertNotIn("#1295b5", CSS)

    def test_every_hue_has_five_shades(self):
        for hue, shades in PALETTES.items():
            for i, hexa in enumerate(shades.split(), 1):
                self.assertIn("--%s-%d: #%s;" % (hue, i, hexa), CSS, hue)

    def test_every_primary_defines_every_role(self):
        for primary in PALETTES:
            block = re.search(r'(?::root, )?:root\[data-primary="%s"\] \{([^{}]*)\}' % primary, CSS).group(1)
            for role in ("--primary:", "--primary-1:", "--primary-3:", "--primary-5:", "--crumb:"):
                self.assertIn(role, block, primary)
                for fixed in ("--sun-2:", "--sun-3:", "--away-circle:", "--away-icon:"):
                    self.assertNotIn(fixed, block, primary)

    def test_scenes_and_security_icons_are_one_set_for_every_primary(self):
        block = re.search(r"\n:root \{([^{}]*--sun-2:[^{}]*)\}", CSS).group(1)
        for role in ("--sun-2: var(--orange-2);", "--sun-3: var(--orange-3);", "--away-icon: var(--green-2);"):
            self.assertIn(role, block)

    def test_idle_scenes_and_security_icons_are_one_colour_in_both_themes(self):
        self.assertIn("--ui-icon-circle-color: #7d8686;", CSS)

    def test_every_theme_defines_the_hue_tokens(self):
        for name in ("theme-dark.css", "theme-light.css"):
            text = (ROOT / "static/css" / name).read_text(encoding="utf-8")
            for token in PALETTES:
                self.assertIn("--tetrad-%s:" % token, text, name)

    def test_links_and_the_logo_take_the_primary(self):
        self.assertIn("a:where(:not([class])) {\n  color: var(--primary);", CSS)
        logo = CSS[CSS.index(".dashboard-standard-header .dashboard-home-logo {"):]
        self.assertIn("background-color: var(--primary);", logo[:logo.index("}")])


if __name__ == "__main__":
    unittest.main()
