"""Home polish: subdued title icons and names, the Now playing bar, and Recently added photo spacing."""
import re
import unittest
from pathlib import Path

CSS = (Path(__file__).resolve().parents[3] / "static/css/style.css").read_text()


def rule(selector):
    found = re.findall("\n" + re.escape(selector) + r"\s*\{([^}]*)\}", CSS)
    assert found, selector
    return found[-1]


class HomePolish(unittest.TestCase):
    def test_title_icons_and_names_are_subdued(self):
        brand = rule(".dashboard-home .dashboard-home-nowplaying-brand")
        self.assertIn("--ui-icon-circle-color: var(--subdued-control);", brand)
        self.assertIn("color: var(--subdued-control);", brand)

    def test_the_now_playing_bar_matches_the_gauge_arcs(self):
        track = rule(".dashboard-home-nowplaying-track")
        self.assertIn("block-size: calc(var(--control-size) * 6 / 44);", track)
        self.assertIn("background: var(--mode-circle-idle);", track)
        self.assertIn("border-radius: 999px;", rule(".dashboard-home-nowplaying-track > span"))
        self.assertIn("stroke-width: 6;", rule(".dashboard-home-environment-track,\n.dashboard-home-environment-fill"))

    def test_recently_added_photos_are_spaced_like_the_media_rows(self):
        self.assertIn("\n.dashboard-home-album-row {\n  gap: var(--inner-space);\n}", CSS)
        self.assertIn("\n.dashboard-home-album-rows {\n  gap: var(--outer-space);\n}", CSS)


if __name__ == "__main__":
    unittest.main()
