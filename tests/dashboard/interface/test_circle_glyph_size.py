import unittest
from pathlib import Path


STYLE = (Path(__file__).resolve().parents[3] / "static" / "css" / "style.css").read_text(encoding="utf-8")


class CircleGlyphSizeTests(unittest.TestCase):
    def test_one_size_for_every_circle_button_and_device_card_button(self):
        self.assertIn("--circle-glyph-size: calc(1.375rem * var(--text-scale));", STYLE)
        self.assertIn(
            ":is(.dashboard-home-mode-circle:not(.dashboard-home-nowplaying-brand), "
            ".smart-home-filter-circle, .settings-tile-circle, .videos-circle) > .koti-icon,\n"
            ":is(#clientCards.room-dashboard, #clientCards .smart-zones) :is(.dashboard-device-card, .cameracard, .tapo-camera-card) "
            ".icon-btn .koti-icon {\n"
            "  --icon-size: var(--circle-glyph-size);\n",
            STYLE,
        )

    def test_card_search_and_ellipsis_use_the_same_size(self):
        self.assertIn(
            ".card-tool .koti-icon {\n  --icon-size: var(--circle-glyph-size);\n",
            STYLE,
        )


if __name__ == "__main__":
    unittest.main()
