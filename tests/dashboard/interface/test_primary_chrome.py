import re
import unittest
from pathlib import Path

CSS_DIR = Path(__file__).resolve().parents[3] / "static/css"
STYLE = (CSS_DIR / "style.css").read_text(encoding="utf-8")


class PrimaryChromeTests(unittest.TestCase):
    def test_hover_look_is_tinted_by_the_primary(self):
        block = re.search(r"--tapo-card-menu-hover-bg:(.*?);\n  --tapo-card-menu-border", STYLE, re.S).group(1)
        self.assertIn("var(--primary)", block)
        self.assertNotIn("var(--system)", block)
        self.assertIn("--tapo-card-menu-hover-border: color-mix(in srgb, var(--primary)", STYLE)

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
        for name, colour in (("home", "transparent"), ("arcade", "var(--purple-4)"), ("library", "var(--green-4)"),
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

    def test_footer_button_shapes_are_house_portrait_and_round_on_the_same_button_size(self):
        house = (CSS_DIR.parent / "img/dashboard-icons/koti__footer-house.svg").read_text(encoding="utf-8")
        self.assertIn('<rect fill="#000" x="650" y="140"', house)  # the chimney
        for name in ("controls", "monitor", "sensors"):
            self.assertIn('.aside-link[data-aside="%s"] .aside-circle' % name, STYLE)
        self.assertIn('mask: url("../img/dashboard-icons/koti__footer-house.svg") center / 100% 100% no-repeat;', STYLE)
        for name in ("contacts", "documents", "wiki"):
            self.assertIn('.aside-link[data-aside="%s"] .aside-circle' % name, STYLE)
        self.assertIn("inline-size: calc(var(--control-size) * .773);\n    border-radius: var(--inner-radius);", STYLE)
        # Settings keeps its white gear with no circle; Contacts takes the palette's yellow-5.
        self.assertIn('.aside-link[data-aside="settings"] { --aside-circle-bg: transparent; --aside-circle-color: #fff; }', STYLE)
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
