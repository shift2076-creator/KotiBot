"""The muted teal of 2026-12-27 matches the other header colours and replaces the grey-looking ones."""

import pathlib
import unittest

CSS = (pathlib.Path(__file__).resolve().parents[3] / "static/css/style.css").read_text(encoding="utf-8")
WEATHER = ':root:not([data-theme="light"]) .dashboard-home-environment-section '


class MutedTealTests(unittest.TestCase):
    def test_tiles_use_the_muted_teal(self):
        self.assertIn(":root { --muted-teal: #2f4c4b; }", CSS)
        self.assertIn('.aside-link[data-aside="wiki"] { --aside-tile-bg: var(--muted-teal); }', CSS)
        self.assertNotIn("#454f4f", CSS)

    def test_weather_shapes_use_the_teals(self):
        for rule in (
            ".dashboard-home-environment-room::before {\n  background: var(--muted-teal);",
            ".dashboard-home-environment-track:not(.is-night) {\n  stroke: var(--muted-teal);",
            ".dashboard-home-environment-fill {\n  stroke: var(--gauge-color, var(--secondary));",
        ):
            self.assertIn(WEATHER + rule, CSS)


if __name__ == "__main__":
    unittest.main()
