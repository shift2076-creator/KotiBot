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
    def test_card_headers_are_white_on_their_footer_hue(self):
        brand = rule(".dashboard-home .dashboard-home-nowplaying-brand")
        self.assertIn("--ui-icon-circle-color: #fff;", brand)
        self.assertIn("color: #fff;", brand)
        head = rule(".dashboard-home :is(.dashboard-home-nowplaying-head, .dashboard-home-environment-head)")
        self.assertIn("background: var(--home-head-bg, var(--dashboard-footer-bg, var(--dashboard-aside-bg)));", head)
        for cards, colour in (
            (".dashboard-home-light-section", "#514d39"),
            (".dashboard-home-arm-section", "#563735"),
            ("[data-home-jukebox-shelf]", "#58413a"),
            ("[data-home-arcade-shelf]", "#3e3a4c"),
            (":is(.dashboard-home-environment-section, [data-home-docs-shelf], [data-home-photos-shelf])", "var(--muted-teal)"),
            ("[data-home-library-shelf]", "#414f40"),
            ("[data-home-media-shelf]", "#563735"),
        ):
            self.assertIn(f".dashboard-home {cards} {{ --home-head-bg: {colour}; }}", CSS)

    def test_steam_header_and_play_button_are_steam_blue(self):
        self.assertIn(".dashboard-home [data-home-steam-shelf] { --home-head-bg: #3d414d; }", CSS)
        self.assertIn("--ui-icon-circle-bg: var(--blue-5);", CSS)
        self.assertIn("--blue-5: #3F6CB4;", CSS)

    def test_only_linked_card_titles_cast_a_shadow(self):
        filtered = CSS[CSS.index("\n.dashboard-home-pager,\n.dashboard-header-scope,"):]
        filtered = filtered[:filtered.index("{")]
        self.assertIn("a.dashboard-home-nowplaying-brand,", filtered)
        self.assertNotIn("\n.dashboard-home-nowplaying-brand,", filtered)
        self.assertNotIn("card-tool", filtered)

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
