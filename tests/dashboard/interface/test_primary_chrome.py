import re
import unittest
from pathlib import Path

CSS_DIR = Path(__file__).resolve().parents[3] / "static/css"
STYLE = (CSS_DIR / "style.css").read_text(encoding="utf-8")


class PrimaryChromeTests(unittest.TestCase):
    def test_hover_look_is_a_neutral_halo_with_no_border(self):
        self.assertIn("--tapo-card-menu-hover-bg: radial-gradient(75% 130% at 50% 0%, var(--hover-halo), transparent) border-box, var(--btn-hover-bg);", STYLE)
        self.assertIn("--tapo-card-menu-hover-border: transparent;", STYLE)
        for name in ("theme-dark.css", "theme-light.css"):
            text = (CSS_DIR / name).read_text(encoding="utf-8")
            r, g, b = re.search(r"--hover-halo: rgba\((\d+), (\d+), (\d+), ", text).groups()
            self.assertEqual({r, g, b}, {r}, name)

    def test_active_footer_link_takes_the_primary(self):
        for selector in (".aside-link.active:not(:hover):not(:focus-visible)", ".dashboard-aside .aside-link.active:not(:hover):not(:focus-visible)"):
            body = re.search(re.escape(selector) + r" \{([^{}]*)\}", STYLE).group(1)
            self.assertIn("color: var(--primary);", body, selector)

    def test_muted_text_and_icons_are_neutral_grey_not_green(self):
        for name in ("theme-dark.css", "theme-light.css"):
            text = (CSS_DIR / name).read_text(encoding="utf-8")
            for token in ("--muted", "--text-attn"):
                value = re.search(token + r": #([0-9a-fA-F]{6});", text).group(1)
                r, g, b = (int(value[i:i + 2], 16) for i in (0, 2, 4))
                self.assertLessEqual(max(r, g, b) - min(r, g, b), 12, "%s %s" % (name, token))

    def test_landscape_footer_buttons_are_coloured_circles_without_rules_or_active_effect(self):
        self.assertNotIn("border-inline-start: 1px solid var(--border);\n  }\n\n  .aside-group-home", STYLE)
        self.assertNotRegex(STYLE, r"\.aside-group \+ \.aside-group")
        self.assertIn(".aside-group .aside-link.active:not(:hover):not(:focus-visible) {\n    color: var(--text);", STYLE)
        for name, colour in (("home", "transparent"), ("arcade", "var(--purple-4)"), ("library", "#5aca4c"),
                             ("jukebox", "var(--orange-4)"), ("theater", "var(--red-4)"),
                             ("controls", "var(--orange-5)"), ("monitor", "var(--purple-5)"),
                             ("sensors", "var(--teal-5)"), ("smarthome", "transparent"),
                             ("documents", "var(--paper)"), ("photos", "var(--paper-teal)"),
                             ("wiki", "#f1f4f4"), ("contacts", "#f1f4f4"), ("settings", "transparent")):
            self.assertIn('.aside-link[data-aside="%s"] { --aside-circle-bg: %s;' % (name, colour), STYLE)
        for name, hue in (("documents", "teal"),):
            self.assertIn("--aside-circle-bg: var(--paper); --aside-circle-color: var(--paper-%s);" % hue, STYLE)
        render = (CSS_DIR.parent / "js/dashboard-render.js").read_text(encoding="utf-8")
        self.assertEqual(render.count('<span class="aside-circle">'), 9)
        self.assertIn('data-aside="${escAttr(service.service)}"', render)

    def test_footer_tiles_are_houses_holding_bare_glyphs(self):
        for name, split in (("down", "54.7%"), ("up", "67.9%")):
            self.assertTrue((CSS_DIR.parent / f"img/dashboard-icons/koti__tile-{name}.svg").is_file())
            self.assertIn(f'url("../img/dashboard-icons/koti__tile-{name}.svg")', STYLE)
            self.assertIn(f"var(--aside-circle-bg)) {split}, var(--aside-tile-bg) 0)", STYLE)
        self.assertIn(".aside-circle > .koti-icon {\n    --icon-size: calc(var(--control-size) * .8);", STYLE)
        self.assertNotRegex(STYLE, r'data-aside="[a-z]+"\] \.aside-circle[ ,{]*\{[^}]*(mask|border-radius)')
        # Contacts takes the palette's yellow-5 on white.
        self.assertIn('.aside-link[data-aside="contacts"] { --aside-circle-bg: #f1f4f4; --aside-circle-color: var(--yellow-5); }', STYLE)

    def test_every_link_lifts_once_on_hover_with_no_loop(self):
        self.assertNotIn("aside-hover", STYLE)
        self.assertNotIn("filter: brightness(1.2);", STYLE)
        lift = STYLE[STYLE.index("/* The link lift"):]
        for selector in ("a[href],", ".aside-link,", ".settings-tile,", ".dashboard-home-light-btn,"):
            self.assertIn(selector, lift)
        self.assertIn("translate: 0 -.25rem;", lift)
        self.assertIn("@media (hover: hover) {", lift)
        self.assertIn("@media (prefers-reduced-motion: reduce) {", lift)
        self.assertNotIn("animation", lift)
        # A card title that is a link only lifts, Weather's too; a plain title does nothing.
        self.assertEqual(lift.count(".dashboard-home-environment-head > .dashboard-home-nowplaying-brand,"), 4)
        self.assertNotRegex(STYLE, r"nowplaying-brand:is\(:hover, :focus-visible\),?\s*\{[^}]*(background|border|color):")
        self.assertNotIn("\n  .dashboard-home-nowplaying-brand,\n  .aside-link[data-aside]\n", STYLE)


if __name__ == "__main__":
    unittest.main()
