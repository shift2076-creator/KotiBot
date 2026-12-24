import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


class StandardHeaderTests(unittest.TestCase):
    def setUp(self):
        self.render = read("static/js/dashboard-render.js")
        self.css = read("static/css/style.css")
        self.block = self.css[self.css.index("/* Standard page header"):self.css.index("/* Settings pages:")]

    def test_every_page_uses_one_header_with_a_word_breadcrumb(self):
        for trail in ('home: ["KotiBot"]', 'smarthome: ["KotiBot", "Smart Home"]', 'controls: ["KotiBot", "Controls"]',
                      'monitor: ["KotiBot", "Monitor"]', 'sensors: ["KotiBot", "Sensors"]', 'activity: ["KotiBot", "Activity"]'):
            self.assertIn(trail, self.render)
        # Plain words joined by a space: no separator glyph; colour alternation is CSS only.
        self.assertIn('${part}</span>`', self.render)
        self.assertIn(').join(" ")', self.render)
        self.assertIn("dashboardHeaderCrumbs(\n      DASHBOARD_HEADER_TRAILS[mode]", self.render)
        # A page change rewrites only the title, never the logo.
        self.assertIn('header.dataset.dashboardPage !== mode', self.render)
        self.assertNotIn("dashboard-home-logo", self.render)

    def test_the_header_is_one_static_element_shared_by_every_page(self):
        template = read("templates/index.html")
        self.assertEqual(template.count('id="dashboardHeader"'), 1)
        self.assertEqual(template.count('class="dashboard-home-logo"'), 1)
        self.assertNotIn("img/KotiBot.svg", template)
        # It sits in the app shell above every page section, so no per-page section rule can move it.
        shell = template[template.index('<div class="app-main">'):]
        self.assertLess(shell.index('id="dashboardHeader"'), shell.index('id="sectionClients"'))
        self.assertNotIn("dashboard-home-hero", self.render)
        self.assertNotIn("dashboard-grouped-hero", self.render)
        # The logo row has a fixed height, so the logo sits at the same place with or without a nav.
        self.assertIn("block-size: var(--dashboard-header-block-size);", self.block)

    def test_crumb_colours_alternate(self):
        self.assertIn(".dashboard-home-title > :nth-child(even)", self.block)
        self.assertIn("--dashboard-crumb-accent: var(--crumb);", read("static/css/theme-dark.css"))
        self.assertIn("--dashboard-crumb-accent: var(--crumb);", read("static/css/theme-light.css"))

    def test_every_crumb_but_the_last_goes_back_home(self):
        self.assertIn('class="dashboard-header-crumb" type="button" data-dashboard-action="aside-home"', self.render)
        self.assertIn('aria-current="page"', self.render)

    def test_the_brand_appears_once_per_page(self):
        self.assertNotIn("aside-brand", self.render)
        self.assertNotIn("aside-brand", self.css)

    def test_the_smart_home_filter_lives_in_the_header_nav(self):
        self.assertIn('"#dashboardHeader [data-dashboard-header-nav]"', self.render)
        self.assertIn("slot.prepend(row)", self.render)

    def test_settings_is_on_every_page_and_notifications_only_on_the_dashboard(self):
        template = read("templates/index.html")
        tools = template[template.index('class="dashboard-header-tools'):template.index('id="sectionClients"')]
        # Settings is last, so it is the rightmost; the bell is rendered only for Admins.
        self.assertLess(tools.index("show-pivault-notifications"), tools.index("aside-show-settings"))
        self.assertLess(tools.index("{% if is_admin"), tools.index("show-pivault-notifications"))
        self.assertLess(tools.index("{% endif %}"), tools.index("aside-show-settings"))
        self.assertIn('#dashboardHeader[data-dashboard-page="home"] .dashboard-header-notifications', self.block)
        self.assertIn("body[data-settings-page] .dashboard-header-nav > :not(.dashboard-header-tools)", self.css)
        self.assertIn("slot.prepend(row);", read("static/js/dashboard-videos.js"))
        # The first count waits for the deferred action script that defines it.
        main = read("static/js/dashboard-main.js")
        self.assertIn("window.ensureDashboardModalShells?.();\n  window.syncDashboardHeaderNotifications?.();", main)
        self.assertIn("is_admin=bool(session_role) and session_role() == 'admin'", read("server_core/routes.py"))

    def test_the_header_is_a_borderless_footer_coloured_band_with_a_square_logo(self):
        self.assertIn("background: var(--dashboard-footer-bg, var(--dashboard-aside-bg));", self.block)
        self.assertIn("aspect-ratio: 1 / 1;", self.block)
        self.assertIn("flex: none;", self.block)
        self.assertIn("color: var(--text);", self.block)
        self.assertNotIn("font-size", self.block)
        self.assertNotIn("var(--muted)", self.block)
        self.assertNotRegex(self.block, r"(?m)^\s*border(?!-image)[-a-z]*:[ ]+(?!0;|none;)\S")

    def test_the_search_bar_sits_between_the_title_and_the_buttons_on_the_dashboard(self):
        template = read("templates/index.html")
        brand, search, nav = (template.index(mark) for mark in
                              ('class="dashboard-header-brand"', 'id="headerSearch"', 'class="dashboard-header-nav"'))
        self.assertTrue(brand < search < nav)
        form = template[template.index('id="headerSearch"'):template.index("</form>", template.index('id="headerSearch"'))]
        # The magnifying glass, then one flat scope button (hard drive or globe and a tiny triangle), then the box.
        self.assertNotIn("<a ", form)  # the magnifying glass is a picture, not a link
        self.assertTrue(form.index("dashboard-header-search-mark") < form.index("data-search-scope") < form.index("dashboard-header-search-input"))
        self.assertEqual(form.count('class="dashboard-header-scope"'), 1)
        self.assertIn("koti-fa-hard-drive", form)
        self.assertIn("dashboard-header-scope-caret", form)
        self.assertIn("--koti-icon-color: var(--teal-4);", self.css)
        self.assertIn('.dashboard-header-scope[data-scope="web"] {\n  --koti-icon-color: var(--red-4);', self.css)
        self.assertNotIn("dashboard-header-kotibot", form + self.css)
        self.assertNotIn("data-search-web", template)
        self.assertNotIn('type="submit"', form)
        self.assertIn('#dashboardHeader[data-dashboard-page="home"] .dashboard-header-search', self.css)
        self.assertNotIn("data-home-search", self.render)

    def test_the_filter_row_has_no_bar_of_its_own(self):
        start = self.css.index(".smart-home-filter {")
        rule = self.css[start:self.css.index("}", start)]
        self.assertNotIn("background", rule)
        self.assertNotIn("padding", rule)


if __name__ == "__main__":
    unittest.main()
