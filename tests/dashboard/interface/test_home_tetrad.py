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
    '.dashboard-home-light-btn[data-mode="day"]': "teal-4",
    '.dashboard-home-light-btn[data-mode="evening"]': "teal-5",
    '.dashboard-home-arm-btn[data-mode="day"]': "green-5",
    ':is(.dashboard-home-light-btn, .dashboard-home-arm-btn)[data-mode="night"]': "purple-5",
    ':is(.dashboard-home-light-btn, .dashboard-home-arm-btn)[data-mode="away"]': "red-5",
}


class HomeTetradTests(unittest.TestCase):
    def test_each_mode_has_its_circle_colour(self):
        for selector, shade in MODES.items():
            self.assertIn("%s {\n  --dashboard-home-mode-circle-bg: var(--%s);\n}" % (selector, shade), CSS)

    def test_scenes_and_security_icons_are_flat_white(self):
        self.assertIn("--dashboard-home-mode-icon-active: #fff;", CSS)
        self.assertNotIn("mode-icon-filter", CSS)

    def test_document_icons_are_white_pages_with_coloured_symbols(self):
        self.assertIn(".dashboard-home-docs-icon { --koti-icon-color: var(--paper); }", CSS)
        for kind, hue in (("file-pdf", "red"), ("file-word", "orange"), ("file-excel", "green"), ("file-csv", "green"),
                          ("file-powerpoint", "orange"), ("file-image", "teal")):
            self.assertIn(".koti-fa-%s { --symbol-color: var(--paper-%s);" % (kind, hue), CSS)

    def test_at_home_is_a_house(self):
        self.assertIn('dashboardIconHtml("house", "dashboard-home-mode-icon")}</span>\n          <span>At Home</span>',
                      (ROOT / "static/js/dashboard-render.js").read_text(encoding="utf-8"))
        self.assertIn('label: "At Home", icon: "house"', (ROOT / "static/js/dashboard-actions.js").read_text(encoding="utf-8"))

    def test_the_old_cyan_circle_is_gone(self):
        self.assertNotIn("#1295b5", CSS)

    def test_every_hue_has_five_shades(self):
        for hue, shades in PALETTES.items():
            for i, hexa in enumerate(shades.split(), 1):
                self.assertIn("--%s-%d: #%s;" % (hue, i, hexa), CSS, hue)

    def test_teal_is_the_primary_and_green_the_secondary(self):
        block = re.search(r"\n:root \{([^{}]*--primary:[^{}]*)\}", CSS).group(1)
        for role in ("--primary: var(--tetrad-teal);", "--primary-5: var(--teal-5);", "--crumb: var(--tetrad-green);"):
            self.assertIn(role, block)

    def test_idle_scenes_and_security_icons_are_one_colour_in_both_themes(self):
        self.assertIn("--ui-icon-circle-color: #6e8e8e;", CSS)

    def test_every_theme_defines_the_hue_tokens(self):
        for name in ("theme-dark.css", "theme-light.css"):
            text = (ROOT / "static/css" / name).read_text(encoding="utf-8")
            for token in PALETTES:
                self.assertIn("--tetrad-%s:" % token, text, name)

    def test_links_take_the_primary_and_the_logo_keeps_its_own_colours(self):
        self.assertIn("a:where(:not([class])) {\n  color: var(--primary);", CSS)
        logo = CSS[CSS.index(".dashboard-standard-header .dashboard-home-logo {"):]
        mark = 'background: url("/static/img/favicons/favicon.svg") center / contain no-repeat;'
        self.assertIn(mark, logo[:logo.index("}")])
        self.assertNotIn("--primary", logo[:logo.index("}")])
        home = CSS[CSS.index(".koti-icon.aside-home-icon::before {"):]
        self.assertIn(mark, home[:home.index("}")])
        svg = (ROOT / "static/img/favicons/favicon.svg").read_text(encoding="utf-8")
        self.assertIn('fill="#FFFFFF"', svg)
        self.assertIn('fill="#4BC6C6"', svg)
        # Pupils (owner's sliders): drawn over the white eyes and under the teal lids.
        pupils = ['<circle cx="%d" cy="638" r="82.5" fill="#0F0F0F"/>' % x for x in (377, 697)]
        for pupil in pupils:
            self.assertLess(svg.index('fill="#FFFFFF"'), svg.index(pupil))
            self.assertLess(svg.index(pupil), svg.index('fill="#4BC6C6"'))

    def test_the_footer_home_logo_has_no_circle_and_fills_its_space(self):
        self.assertIn('.aside-link[data-aside="home"] { --aside-circle-bg: transparent; }', CSS)
        self.assertIn(".aside-circle > .koti-icon.aside-home-icon { --icon-size: var(--control-size); }", CSS)


if __name__ == "__main__":
    unittest.main()
