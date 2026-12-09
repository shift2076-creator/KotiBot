import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
CSS = (ROOT / "static/css/style.css").read_text(encoding="utf-8")
MODES = {
    "day": ("#78DCDC", "#FF953D"),
    "evening": ("#2AB3B3", "#FFA860"),
    "night": ("#007D7D", "#fff"),
    "away": ("#04490A", "#56E356"),
}


class HomeTetradTests(unittest.TestCase):
    def test_scenes_and_security_modes_use_the_tetrad_pairs(self):
        for mode, (circle, icon) in MODES.items():
            body = re.search(r'\[data-mode="%s"\] \{([^{}]*)\}' % mode, CSS).group(1)
            self.assertIn("--dashboard-home-mode-circle-bg: %s;" % circle, body, mode)
            self.assertIn("--dashboard-home-mode-icon-active: %s;" % icon, body, mode)

    def test_the_old_cyan_circle_is_gone(self):
        self.assertNotIn("#1295b5", CSS)

    def test_every_theme_defines_the_tetrad_tokens(self):
        for name in ("theme-dark.css", "theme-light.css"):
            text = (ROOT / "static/css" / name).read_text(encoding="utf-8")
            for token in ("teal", "red", "green", "orange"):
                self.assertIn("--tetrad-%s:" % token, text, name)


if __name__ == "__main__":
    unittest.main()
