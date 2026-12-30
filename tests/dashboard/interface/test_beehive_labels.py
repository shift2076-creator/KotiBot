import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
CSS = (ROOT / "static/css/style.css").read_text(encoding="utf-8")


def rule(selector):
    body = CSS[CSS.index(f"\n{selector} {{"):]
    return body[:body.index("}")]


class BeehiveLabelTests(unittest.TestCase):
    def test_the_row_pointing_up_puts_its_names_first(self):
        self.assertIn("order: 1;", rule(".dashboard-home-hive-tile.is-up > :first-child"))

    def test_names_keep_clear_of_the_point_in_both_rows(self):
        self.assertIn("margin-block-end: var(--hive-name-clear);",
                      rule(".dashboard-home-hive-tile.is-down > .dashboard-home-jukebox-by"))
        self.assertIn("margin-block-start: var(--hive-name-clear);",
                      rule(".dashboard-home-hive-tile.is-up > .dashboard-home-jukebox-name"))

    def test_the_comb_casts_one_shadow_and_its_art_none(self):
        self.assertIn("drop-shadow(", rule(".dashboard-home-rows.is-beehive"))
        art = rule(".dashboard-home .dashboard-home-rows.is-beehive .dashboard-home-hive-tile "
                   ":is(.dashboard-home-library-cover, .dashboard-home-jukebox-cover)")
        self.assertIn("border-radius: 0;", art)
        inside = rule(".dashboard-home .dashboard-home-rows.is-beehive .dashboard-home-hive-tile *")
        for line in ("box-shadow: none;", "text-shadow: none;", "filter: none;"):
            self.assertIn(line, inside)

    def test_documents_use_the_shared_house(self):
        js = (ROOT / "static/js/dashboard-documents-shelf.js").read_text(encoding="utf-8")

        self.assertIn("dashboardCardSections.hiveTile(", js)
        self.assertIn("dashboardCardSections.hiveRow(", js)
        for own in ("docs-hive-row", "docs-tile.dashboard-home-hive-tile"):
            self.assertNotIn(own, CSS)

if __name__ == "__main__":
    unittest.main()
