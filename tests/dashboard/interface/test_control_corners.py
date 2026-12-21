"""The Services and Add User pages use the site's own buttons and boxes, rounder cards behind them."""

import unittest
from pathlib import Path

STATIC = Path(__file__).resolve().parents[3] / "static"


def rule(css, selector):
    start = css.index(f"\n{selector} {{")
    return css[start:css.index("}", start)]


class SharedControlTests(unittest.TestCase):
    def test_no_private_button_or_box_styles(self):
        css = (STATIC / "css" / "style.css").read_text(encoding="utf-8")
        for name in ("dashboard-services.js", "dashboard-add-user.js"):
            source = (STATIC / "js" / name).read_text(encoding="utf-8")
            self.assertIn('class="client-menu-btn"', source)
            self.assertIn('class="settings-input"', source)
            self.assertNotIn("service-text-button", source)
        self.assertNotIn("service-text-button", css)
        self.assertNotIn(".service-box", css)

    def test_cards_are_rounder_than_the_controls_on_them(self):
        css = (STATIC / "css" / "style.css").read_text(encoding="utf-8")
        modals = (STATIC / "css" / "modals.css").read_text(encoding="utf-8")
        self.assertIn("border-radius: var(--outer-radius);", rule(css, ".service-card"))
        self.assertIn("border-radius: var(--inner-radius);", rule(modals, ".client-menu-btn"))
        self.assertIn("border-radius: var(--inner-radius);", rule(css, ".settings-input"))


if __name__ == "__main__":
    unittest.main()
