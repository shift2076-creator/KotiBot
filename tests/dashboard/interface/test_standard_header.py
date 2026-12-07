import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


class StandardHeaderTests(unittest.TestCase):
    def setUp(self):
        self.render = read("static/js/dashboard-render.js")
        self.css = read("static/css/style.css")
        self.block = self.css[self.css.index("/* Standard page header"):]

    def test_every_page_uses_one_header_with_a_word_breadcrumb(self):
        for trail in ('home: ["KotiBot"]', 'smarthome: ["KotiBot", "Smart Home"]', 'controls: ["KotiBot", "Controls"]',
                      'monitor: ["KotiBot", "Monitor"]', 'sensors: ["KotiBot", "Sensors"]', 'activity: ["KotiBot", "Activity"]'):
            self.assertIn(trail, self.render)
        # Plain words joined by a space: no separator glyph and no second colour.
        self.assertIn('${part}</span>`', self.render)
        self.assertIn(').join(" ")', self.render)
        self.assertIn("dashboardHeaderMarkup(DASHBOARD_HEADER_TRAILS.home)", self.render)
        self.assertIn("dashboardHeaderMarkup(DASHBOARD_HEADER_TRAILS[mode]", self.render)
        # A page change rebuilds the trail.
        self.assertIn("previousMode !== mode", self.render)

    def test_every_crumb_but_the_last_goes_back_home(self):
        self.assertIn('class="dashboard-header-crumb" type="button" data-dashboard-action="aside-home"', self.render)
        self.assertIn('aria-current="page"', self.render)

    def test_the_brand_appears_once_per_page(self):
        self.assertNotIn("aside-brand", self.render)
        self.assertNotIn("aside-brand", self.css)

    def test_the_smart_home_filter_lives_in_the_header_nav(self):
        self.assertIn('":scope > .dashboard-grouped-hero [data-dashboard-header-nav]"', self.render)
        self.assertIn("slot.appendChild(row)", self.render)

    def test_the_header_has_no_background_and_a_square_logo(self):
        self.assertIn("background: none;", self.block)
        self.assertIn("aspect-ratio: 1 / 1;", self.block)
        self.assertIn("flex: none;", self.block)
        self.assertIn("color: var(--text);", self.block)
        self.assertIn("font-size: 1.375rem;", self.block)
        self.assertNotIn("var(--muted)", self.block)
        self.assertNotRegex(self.block, r"(?m)^\s*border[-a-z]*:[ ]+(?!0;|none;)\S")

    def test_the_filter_row_has_no_bar_of_its_own(self):
        start = self.css.index(".smart-home-filter {")
        rule = self.css[start:self.css.index("}", start)]
        self.assertNotIn("background", rule)
        self.assertNotIn("padding", rule)


if __name__ == "__main__":
    unittest.main()
