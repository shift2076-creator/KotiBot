import unittest
from pathlib import Path


CSS = (Path(__file__).resolve().parents[3] / "static/css/style.css").read_text(encoding="utf-8")


def rule(selector):
    body = CSS[CSS.index(f"\n{selector} {{"):]
    return body[:body.index("}")]


class BeehiveLabelTests(unittest.TestCase):
    def test_the_row_pointing_up_puts_its_names_first(self):
        self.assertIn("order: 1;", rule(".dashboard-home-hive-tile.is-up > :first-child"))

    def test_names_keep_clear_of_the_point_in_both_rows(self):
        self.assertIn("margin-block: .0625rem var(--hive-name-clear);",
                      rule(".dashboard-home-hive-tile.is-down > .dashboard-home-docs-name"))
        self.assertIn("margin-block: var(--hive-name-clear) .0625rem;",
                      rule(".dashboard-home-hive-tile.is-up > .dashboard-home-docs-name"))
        self.assertIn("margin-block-end: var(--hive-name-clear);",
                      rule(".dashboard-home-hive-tile.is-down > .dashboard-home-jukebox-by"))
        self.assertIn("margin-block-start: var(--hive-name-clear);",
                      rule(".dashboard-home-hive-tile.is-up > .dashboard-home-jukebox-name"))

    def test_the_comb_casts_one_shadow(self):
        self.assertIn("drop-shadow(", rule(".dashboard-home-rows.is-beehive,\n.dashboard-home-docs-grid.is-hive"))

    def test_a_hovered_house_keeps_its_colours(self):
        for end in ("is-down", "is-up"):
            self.assertIn(f".dashboard-home-docs-tile.dashboard-home-hive-tile.{end}:is(:hover, :focus-visible) {{", CSS)


if __name__ == "__main__":
    unittest.main()
