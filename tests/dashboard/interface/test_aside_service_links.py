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
        # Office is Contacts (a button), then these; Media is alphabetical and includes Photos.
        self.assertEqual(re.findall(r'label: "([^"]+)"', top), ["Documents", "Wiki"])
        self.assertEqual(re.findall(r'label: "([^"]+)"', ent), ["Arcade", "Jukebox", "Library", "Photos", "Theater"])
        self.assertNotIn("DASHBOARD_ASIDE_SERVICES_WIKI", self.render)
        self.assertIn('data-dashboard-action="show-contacts"', self.render[self.render.index('aside-group-docs">'):])
        self.assertIn('service: "wiki"', top)
        self.assertIn('service: "documents"', top)
        for target in ('service: "library"', 'service: "arcade"', 'service: "jukebox"', 'service: "theater"', 'service: "photos"'):
            self.assertIn(target, ent)

    def test_nav_groups_and_order(self):
        nav = self.render[self.render.index('<nav class="aside-nav">'):]
        nav = nav[:nav.index("</nav>")]
        order = [
            nav.index("aside-group-brand"),
            nav.index('id="asideHomeLogoToggle"'),
            nav.index("aside-group-home"),
            nav.index('id="asideRenderSensorsToggle"'),
            nav.index("dashboardAsideServiceLinksHtml(DASHBOARD_ASIDE_SERVICES_TOP)"),
            nav.index("dashboardAsideServiceLinksHtml(DASHBOARD_ASIDE_SERVICES_ENTERTAINMENT)"),
            nav.index('id="asideSettingsToggle"'),
        ]
        wiki = nav[nav.index("aside-group-settings"):]
        self.assertIn('id="asideSettingsToggle"', wiki)
        self.assertNotIn('<div class="aside-group ', wiki)
        self.assertNotIn("aside-brand-subtitle", self.render)
        self.assertEqual(order, sorted(order))
        self.assertEqual(nav.count('class="aside-group '), 5)
        # The footer shows no group names (owner, 2026-12-18).
        self.assertNotIn("aside-group-title", nav)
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
        self.assertNotIn("--aside-columns", css)
        for token in ("--control-size", "--text-scale"):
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

    def test_footer_tiles_are_named_and_placed_by_the_layout_module(self):
        css = (ROOT / "static/css/style.css").read_text(encoding="utf-8")
        block = css[css.index("Navigation footer (landscape)"):]
        landscape = block[block.index("@media (min-aspect-ratio: 2/3)"):]
        self.assertIn("column-gap: .75rem;\n    row-gap: var(--outer-space);", landscape)
        self.assertIn("left: var(--x, 0);", landscape)
        self.assertIn("top: var(--y, 0);", landscape)
        self.assertNotIn("@container koti-footer", css)
        # Every tile is named, with the longer names; the groups still have none.
        self.assertIn(".aside-group .aside-label {\n    display: block;", landscape)
        self.assertIn('.aside-group .aside-link[data-aside="settings"] {\n    display: none;', landscape)
        self.assertIn('<span class="aside-label-wide">KotiBot<br>Dashboard</span>', self.render)
        self.assertIn('lead: "Offline"', self.render)
        self.assertNotIn("aside-group-title", css)
        index = (ROOT / "templates/index.html").read_text(encoding="utf-8")
        self.assertLess(index.index("dashboard-honeycomb.js"), index.index("dashboard-aside-layout.js"))
        self.assertLess(index.index("dashboard-aside-layout.js"), index.index("dashboard-render.js"))
        self.assertIn("window.layoutDashboardAside?.(el);", self.render)

    def test_combined_smart_home_is_the_yellow_mark_and_is_centred(self):
        nav = self.render[self.render.index('<nav class="aside-nav">'):]
        nav = nav[:nav.index("</nav>")]
        self.assertIn('aside-group-home ${combinedView ? "aside-group-combined" : ""}', nav)
        self.assertIn('dashboardIconHtml("kotibot", "aside-smarthome-icon")', nav)
        self.assertNotIn("aside-group-title", nav)
        layout = (ROOT / "static/js/dashboard-aside-layout.js").read_text(encoding="utf-8")
        self.assertIn("window.dashboardHoneycomb(used.map(links => links.length)", layout)
        css = (ROOT / "static/css/style.css").read_text(encoding="utf-8")
        self.assertIn('background: url("/static/img/favicons/kotibot-smart-home.svg") center / contain no-repeat;', css)
        svg = (ROOT / "static/img/favicons/kotibot-smart-home.svg").read_text(encoding="utf-8")
        for colour in ("#D05E00", "#4BC6C6", "#F4F8F8", "#007A7A", "#E8C500"):
            self.assertIn(colour, svg)
        # The eyes are still there: pupils drawn under the lids.
        self.assertIn('<circle cx="365" cy="638" r="82.5" fill="#0F0F0F"/>', svg)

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
        for group in ("aside-group-docs", "aside-group-entertainment", "aside-group-settings"):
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
