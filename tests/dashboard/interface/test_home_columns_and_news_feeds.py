import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def read(name):
    return (ROOT / name).read_text(encoding="utf-8")


class HomeColumnsAndNewsFeedsTests(unittest.TestCase):
    def setUp(self):
        self.render = read("static/js/dashboard-render.js")
        self.events = read("static/js/dashboard-events.js")
        self.actions = read("static/js/dashboard-actions.js")
        self.css = read("static/css/style.css")

    def test_home_cards_are_in_three_columns_in_the_requested_order(self):
        markup = self.render[self.render.index("const homeControlsMarkup = `"):]
        markup = markup[:markup.index("`;")]
        columns = markup.split('<div class="dashboard-home-column">')[1:]
        self.assertEqual(len(columns), 3)
        order = ('aria-label="Scenes"', 'aria-label="Security"', "data-home-docs-shelf")
        self.assertEqual(sorted(order, key=columns[0].index), list(order))
        order = ("data-home-search", "data-home-weather", "data-home-news-shelf")
        self.assertEqual(sorted(order, key=columns[1].index), list(order))
        self.assertIn("data-home-media-shelf", columns[2])
        self.assertLess(markup.index("data-home-matter-found-slot"), markup.index('dashboard-home-column'))

    def test_three_even_columns_then_two_then_one(self):
        two = self.css[self.css.index("@media (min-width: 48rem) {\n  .dashboard-home-control-wrap.dashboard-home-columns"):]
        self.assertIn("grid-template-columns: repeat(2, minmax(0, 1fr));", two[:two.index("\n}\n")])
        three = self.css[self.css.index("@media (min-width: 1200px) {\n  .dashboard-home-control-wrap"):]
        self.assertIn("grid-template-columns: repeat(3, minmax(0, 1fr));", three[:three.index("\n}\n")])
        self.assertIn("window.syncDashboardHomeColumns?.(home);", self.render)
        self.assertIn("js/dashboard-home-balance.js", read("templates/index.html"))

    def test_found_device_animation_selectors_follow_the_columns(self):
        self.assertNotIn(".dashboard-home-arm-section\n)", self.css)
        self.assertEqual(len(re.findall(r"dashboard-home-matter-found-slot[^{]*~ \.dashboard-home-column", self.css)), 3)

    def test_news_card_is_synced_after_home_renders_and_script_is_loaded(self):
        self.assertIn("window.syncDashboardHomeNewsShelf?.(home);", self.render)
        self.assertIn("js/dashboard-news-shelf.js", read("templates/index.html"))
        self.assertNotIn("innerHTML", read("static/js/dashboard-news-shelf.js"))

    def test_news_rows_end_with_a_kind_icon_and_there_is_no_filter(self):
        shelf = read("static/js/dashboard-news-shelf.js")
        for icon in ("koti-fa-file-lines", "koti-fa-circle-play", "koti-fa-music"):
            self.assertIn(icon, shelf)
        self.assertNotIn("dashboard-activity-filter", shelf)
        self.assertNotIn("news-filter", self.events)
        self.assertNotIn("setDashboardNewsKind", shelf)

    def test_each_feed_has_a_type_button_that_cycles_through_the_kinds(self):
        self.assertIn('"rss-feed-kind"', self.events)
        self.assertIn('"rss-feed-kind"', self.actions)
        self.assertIn('["auto", "video", "audio", "article"]', self.actions)

    def test_news_feeds_has_its_own_section_that_every_user_sees(self):
        group = self.render[self.render.index('dashboardSettingsGroupHtml("My Content"'):]
        group = group[:group.index("])}") + 3]
        self.assertIn('action: "show-rss-feeds"', group)
        line = next(l for l in group.splitlines() if 'action: "show-rss-feeds"' in l)
        self.assertNotIn("admin", line)
        self.assertIn('icon: "koti-fa-rss"', line)
        self.assertNotIn("{ admin: true }", group)

    def test_settings_has_a_news_feeds_window_with_working_actions(self):
        self.assertIn('action: "show-rss-feeds"', self.render)
        modal = self.render[self.render.index('<div id="dashboardRssModal"'):]
        modal = modal[:modal.index('<div id="dashboardNotificationsModal"')]
        self.assertEqual(modal.count("<h1"), 1)
        self.assertEqual(modal.count('class="modal-section-title"'), 2)
        self.assertNotIn("settings-note\"></", modal.replace('id="dashboardRssStatus" class="settings-note" hidden', ""))
        for action in ("show-rss-feeds", "hide-rss-feeds", "rss-feed-add", "rss-feed-toggle", "rss-feed-kind", "rss-feed-remove"):
            self.assertIn(f'"{action}"', self.events, action)
        for fn in ("showDashboardRssModal", "hideDashboardRssModal", "addDashboardRssFeed",
                   "updateDashboardRssFeed", "removeDashboardRssFeed"):
            self.assertIn(f"window.{fn} = ", self.actions, fn)
        self.assertIn('["dashboardRssModal", "hideDashboardRssModal"]', self.events)

    def test_new_window_stays_before_the_users_modal_for_the_icon_count_test(self):
        self.assertLess(self.render.index('<div id="dashboardRssModal"'),
                        self.render.index('<div id="dashboardUsersSettingsModal"'))


if __name__ == "__main__":
    unittest.main()


class HomeSectionLookTests(unittest.TestCase):
    def test_home_sections_are_solid_aside_colour_with_no_blur_or_shadow(self):
        css = read("static/css/style.css")
        start = css.index(".dashboard-home :is(.dashboard-home-matter-found-section")
        rule = css[start:css.index("}", start)]
        self.assertIn("background: var(--dashboard-home-card-bg, var(--dashboard-aside-bg));", rule)
        self.assertIn("box-shadow: none;", rule)
        self.assertNotIn("backdrop-filter", rule)
        self.assertNotIn("--shadow-card", rule)
        self.assertNotIn("--section-bg", rule)

    def test_news_favicon_spans_both_text_lines_and_the_box_has_more_room(self):
        css = read("static/css/style.css")
        self.assertIn("grid-template-columns: 2rem minmax(0, 1fr);", css)
        self.assertIn(".dashboard-home .dashboard-home-news-section {", css)
        self.assertIn("dashboard-home-news-section", read("static/js/dashboard-render.js"))


class NewsBootstrapWiringTests(unittest.TestCase):
    def test_the_first_page_rides_in_the_index_html(self):
        template = read("templates/index.html")
        routes = read("server_core/routes.py")

        self.assertIn("window.KOTIBOT_NEWS_BOOTSTRAP = {{ (news_bootstrap or", template)
        self.assertIn("news_bootstrap=news_bootstrap", routes)
        self.assertIn("kotibot_rss_bootstrap", routes)

    def test_the_cache_is_kept_warm_in_the_running_server(self):
        self.assertIn("'prefetch': True", read("server_core/subsystems.py"))

    def test_late_arrivals_use_the_one_shared_fade(self):
        css = read("static/css/style.css")

        self.assertIn(".koti-fade-in {\n  animation: kotiFadeIn 190ms ease both;", css)
        self.assertIn("window.dashboardFadeIn = function", read("static/js/dashboard-utils.js"))
        self.assertIn("window.dashboardFadeIn(section)", read("static/js/dashboard-media-shelf.js"))
        self.assertIn("window.dashboardFadeIn(node)", read("static/js/dashboard-news-shelf.js"))


class LibraryCardWiringTests(unittest.TestCase):
    def test_the_card_sits_between_arcade_and_theater_and_is_wired(self):
        render = read("static/js/dashboard-render.js")

        self.assertLess(render.index("data-home-library-shelf hidden"), render.index("data-home-media-shelf hidden"))
        self.assertIn("window.syncDashboardHomeLibraryShelf?.(home);", render)
        self.assertIn("js/dashboard-library-shelf.js", read("templates/index.html"))
        self.assertIn("window.KOTIBOT_LIBRARY_BOOTSTRAP = {{ (library_bootstrap or", read("templates/index.html"))
        self.assertIn("library_bootstrap=library_bootstrap", read("server_core/routes.py"))
        self.assertIn("register_calibre_shelf_routes(app, {'security': ctx['security']})", read("server_core/subsystems.py"))


class ArcadeCardWiringTests(unittest.TestCase):
    def test_the_card_leads_the_last_column_and_is_wired(self):
        render = read("static/js/dashboard-render.js")

        self.assertLess(render.index("data-home-arcade-shelf hidden"), render.index("data-home-library-shelf hidden"))
        self.assertIn("window.syncDashboardHomeArcadeShelf?.(home);", render)
        self.assertIn("js/dashboard-arcade-shelf.js", read("templates/index.html"))
        self.assertIn("window.KOTIBOT_ARCADE_BOOTSTRAP = {{ (arcade_bootstrap or", read("templates/index.html"))
        self.assertIn("arcade_bootstrap=arcade_bootstrap", read("server_core/routes.py"))
        self.assertIn("register_arcade_shelf_routes(app, {'security': ctx['security']})", read("server_core/subsystems.py"))


class DocumentsCardWiringTests(unittest.TestCase):
    def test_the_card_sits_in_the_home_markup_and_loads_its_script(self):
        render = read("static/js/dashboard-render.js")

        self.assertIn('data-home-docs-shelf hidden', render)
        self.assertIn("window.syncDashboardHomeDocumentsShelf?.(home);", render)
        self.assertIn("js/dashboard-documents-shelf.js", read("templates/index.html"))

    def test_the_first_page_rides_in_the_html_for_the_signed_in_person(self):
        self.assertIn("window.KOTIBOT_DOCS_BOOTSTRAP = {{ (docs_bootstrap or", read("templates/index.html"))
        routes = read("server_core/routes.py")

        self.assertIn("docs_bootstrap=docs_bootstrap", routes)
        self.assertIn("kotibot_paperless_bootstrap", routes)
        self.assertIn("register_paperless_routes(app, {'security': ctx['security']})", read("server_core/subsystems.py"))

    def test_the_browser_never_holds_a_paperless_token(self):
        js = read("static/js/dashboard-documents-shelf.js")

        self.assertNotIn("Authorization", js)
        self.assertNotIn("Token ", js)
        self.assertIn("/api/shelves/paperless/documents", js)
