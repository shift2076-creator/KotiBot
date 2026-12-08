import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]


class AsideServiceLinksTests(unittest.TestCase):
    def setUp(self):
        self.render = (ROOT / "static/js/dashboard-render.js").read_text(encoding="utf-8")
        self.css = (ROOT / "static/css/kotibot-icons.css").read_text(encoding="utf-8")

    def _list(self, name):
        start = self.render.index(f"const {name} = [")
        return self.render[start:self.render.index("];", start)]

    def test_services_and_their_targets(self):
        top = self._list("DASHBOARD_ASIDE_SERVICES_TOP")
        ent = self._list("DASHBOARD_ASIDE_SERVICES_ENTERTAINMENT")
        self.assertEqual(re.findall(r'label: "([^"]+)"', top), ["Documents", "Photos"])
        wiki = self._list("DASHBOARD_ASIDE_SERVICES_WIKI")
        self.assertEqual(re.findall(r'label: "([^"]+)"', ent), ["Arcade", "Library", "Jukebox", "Theater"])
        self.assertEqual(re.findall(r'label: "([^"]+)"', wiki), ["Wiki"])
        self.assertIn('service: "wiki"', wiki)
        self.assertIn('service: "documents"', top)
        self.assertIn('service: "photos"', top)
        for target in ('service: "library"', 'service: "arcade"', 'service: "jukebox"', 'service: "theater"'):
            self.assertIn(target, ent)

    def test_nav_groups_and_order(self):
        nav = self.render[self.render.index('<nav class="aside-nav">'):]
        nav = nav[:nav.index("</nav>")]
        order = [
            nav.index("aside-group-home"),
            nav.index('id="asideHomeLogoToggle"'),
            nav.index('id="asideRenderSensorsToggle"'),
            nav.index("dashboardAsideServiceLinksHtml(DASHBOARD_ASIDE_SERVICES_TOP)"),
            nav.index("dashboardAsideServiceLinksHtml(DASHBOARD_ASIDE_SERVICES_ENTERTAINMENT)"),
            nav.index("dashboardAsideServiceLinksHtml(DASHBOARD_ASIDE_SERVICES_WIKI)"),
            nav.index('id="asideSettingsToggle"'),
        ]
        # System shares the Wiki column, directly under it.
        wiki = nav[nav.index("aside-group-wiki"):]
        self.assertIn('id="asideSettingsToggle"', wiki)
        self.assertNotIn('<div class="aside-group ', wiki)
        self.assertNotIn("aside-brand-subtitle", self.render)
        self.assertEqual(order, sorted(order))
        self.assertEqual(nav.count('class="aside-group '), 4)
        # The brand lives in the page header, not the footer.
        self.assertNotIn("aside-brand", nav)
        self.assertNotIn("aside-double-space", self.render)

    def test_footer_layout_uses_the_spacing_tokens_and_leaves_portrait_alone(self):
        css = (ROOT / "static/css/style.css").read_text(encoding="utf-8")
        block = css[css.index("Navigation footer (landscape)"):]
        # Outside the landscape query the groups are transparent.
        base = block[:block.index("@media (min-aspect-ratio: 2/3)")]
        self.assertIn(".aside-group {\n  display: contents;", base)
        landscape = block[block.index("@media (min-aspect-ratio: 2/3)"):]
        # Only the narrow aside floats over the page; the wide footer follows the content.
        self.assertIn("order: 2;\n    position: static;", landscape)
        # The aside comes first in the markup, so order puts it after the page.
        self.assertIn("order: 1;", landscape)
        self.assertIn("order: 2;", landscape)
        self.assertIn("flex-direction: column;", landscape)
        self.assertIn(".dashboard-home-hero {\n    display: none;", landscape)
        self.assertEqual(landscape.count("--aside-columns: 2;"), 1)
        for token in ("--outer-space", "--inner-space", "--control-size"):
            self.assertIn(token, landscape)
        # Only the 1px hairlines are fixed sizes; every other size comes from the tokens.
        self.assertNotRegex(landscape, r"(?<![\d.])(?!1px)\d+(?:\.\d+)?px")

    def test_the_logo_can_never_be_squeezed(self):
        css = (ROOT / "static/css/style.css").read_text(encoding="utf-8")
        rule = css[css.index(".dashboard-standard-header .dashboard-home-logo {"):]
        rule = rule[:rule.index("}")]
        for declaration in ("flex: none;", "max-inline-size: none;", "block-size: auto;",
                            "aspect-ratio: 1 / 1;", "object-fit: contain;"):
            self.assertIn(declaration, rule)

    def test_footer_collapses_by_its_own_width(self):
        css = (ROOT / "static/css/style.css").read_text(encoding="utf-8")
        block = css[css.index("Navigation footer (landscape)"):]
        self.assertIn("container: koti-footer / inline-size;", block)
        self.assertIn("minmax(max-content, calc(var(--control-size) * 2.2))", block)
        stacked = block[block.index("@container koti-footer (max-width: 50.5rem)"):]
        stacked = stacked[:stacked.index("@container koti-footer (max-width: 34.5rem)")]
        self.assertIn("flex-wrap: wrap;", stacked)
        # The title stays under the logo and there is no rule line below the brand row.
        self.assertNotIn("flex-direction: row;", stacked)
        self.assertNotIn("border-block-end", stacked)
        grid = block[block.index("@container koti-footer (max-width: 34.5rem)"):]
        self.assertIn("grid-template-columns: repeat(4, minmax(0, 1fr));", grid)
        self.assertIn("repeat(var(--aside-columns, 1), minmax(max-content, 1fr))", stacked)

    def test_portrait_is_four_tabs_plus_a_more_panel(self):
        nav = self.render[self.render.index('<nav class="aside-nav">'):]
        nav = nav[:nav.index("</nav>")]
        sheet_at = nav.index('id="asideMoreSheet"')
        tabs = nav[:sheet_at]
        self.assertEqual(
            re.findall(r'id="(aside\w+Toggle)"', tabs),
            ["asideHomeLogoToggle", "asideRenderSmartHomeToggle", "asideRenderControlsToggle",
             "asideRenderMonitorsToggle", "asideRenderSensorsToggle", "asideMoreToggle"],
        )
        self.assertIn('popovertarget="asideMoreSheet"', tabs)
        for group in ("aside-group-docs", "aside-group-entertainment", "aside-group-wiki"):
            self.assertGreater(nav.index(group), sheet_at)

        css = (ROOT / "static/css/style.css").read_text(encoding="utf-8")
        portrait = css[css.index("--footer-touch-size: var(--control-size);"):]
        portrait = portrait[:portrait.index("body[data-dashboard-render=")]
        self.assertIn("grid-template-columns: repeat(5, minmax(0, 1fr));", portrait)
        self.assertIn("min-block-size: var(--footer-touch-size);", portrait)
        self.assertIn("@supports selector(:popover-open)", portrait)
        # Must outrank the later ".dashboard-aside #asideMoreToggle { display: none }" or More never shows.
        self.assertIn(".dashboard-aside .aside-nav #asideMoreToggle {", portrait)

    def test_the_more_panel_closes_even_when_actions_stop_the_click(self):
        helper = self.render[self.render.index("function closeDashboardAsideSheet"):]
        helper = helper[:helper.index("window.renderDashboardAside = ")]
        self.assertIn("sheet.hidePopover()", helper)
        self.assertRegex(helper, r'(?s)window\.addEventListener\?\.\("click".*?\}, true\);')
        self.assertIn('window.matchMedia?.("(min-aspect-ratio: 2/3)")', helper)

    def test_links_come_from_the_shared_resolver_and_open_safely(self):
        self.assertIn("window.dashboardServiceUrl(service.service)", self.render)
        helper = self.render[self.render.index("function dashboardAsideServiceLinksHtml"):]
        helper = helper[:helper.index("window.renderDashboardAside")]
        self.assertIn('target="_blank"', helper)
        self.assertIn('rel="noopener noreferrer"', helper)

    def test_no_link_is_built_from_a_hardcoded_host_or_port(self):
        # Every service link follows the domain the page was opened on (static/js/dashboard-service-links.js).
        self.assertNotIn("192.168.", self.render)
        self.assertNotIn("dashboardServiceHost", self.render)
        self.assertNotRegex(self.render, r"service\.port|tool\.port")
        links = (ROOT / "static/js/dashboard-service-links.js").read_text(encoding="utf-8")
        self.assertIn("kotibot\\.(?:lan|app)", links)
        self.assertIn("dashboard-service-links.js", (ROOT / "templates/index.html").read_text(encoding="utf-8"))

    def test_new_icons_exist_and_are_registered(self):
        for name in ("file-lines", "image", "book", "calendar-days", "globe"):
            self.assertTrue((ROOT / f"static/img/dashboard-icons/fas__{name}.svg").is_file(), name)
            self.assertIn(f'.koti-fa-{name} {{ --koti-icon-url: url("../img/dashboard-icons/fas__{name}.svg"); }}', self.css)


if __name__ == "__main__":
    unittest.main()
