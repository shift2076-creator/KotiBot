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
        for name, colour in (("home", "transparent"), ("arcade", "var(--purple-5)"), ("library", "var(--green-5)"),
                             ("jukebox", "var(--orange-5)"), ("theater", "var(--red-5)"),
                             ("controls", "hsl(120 50% 22%)"), ("monitor", "hsl(253 32% 38%)"),
                             ("sensors", "hsl(180 55% 17%)"), ("smarthome", "hsl(0 50% 24%)"),
                             ("documents", "var(--paper)"), ("photos", "var(--paper)"),
                             ("wiki", "#f1f4f4"), ("contacts", "#f1f4f4"), ("settings", "hsl(0 0% 20%)")):
            self.assertIn('.aside-link[data-aside="%s"] { --aside-circle-bg: %s;' % (name, colour), STYLE)
        for name, hue in (("documents", "teal"), ("photos", "purple")):
            self.assertIn("--aside-circle-bg: var(--paper); --aside-circle-color: var(--paper-%s);" % hue, STYLE)
        render = (CSS_DIR.parent / "js/dashboard-render.js").read_text(encoding="utf-8")
        self.assertEqual(render.count('<span class="aside-circle">'), 9)
        self.assertIn('data-aside="${escAttr(service.service)}"', render)


if __name__ == "__main__":
    unittest.main()
