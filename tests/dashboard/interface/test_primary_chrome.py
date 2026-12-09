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


if __name__ == "__main__":
    unittest.main()
