import re
import unittest
from pathlib import Path


class PageWiringTests(unittest.TestCase):
    """Source checks; the page itself was walked through in a browser."""

    def setUp(self):
        root = Path(__file__).resolve().parents[2]
        self.read = lambda name: (root / name).read_text(encoding="utf-8")

    def test_settings_opens_the_page_and_the_page_is_loaded(self):
        self.assertIn('"show-videos"', self.read("static/js/dashboard-events.js"))
        template = self.read("templates/index.html")
        self.assertIn('id="sectionVideos"', template)
        self.assertIn("js/dashboard-videos.js", template)
        self.assertIn("document.body.dataset.videosOpen", self.read("static/js/dashboard-render.js"))

    def test_untrusted_names_are_never_written_as_markup(self):
        page = self.read("static/js/dashboard-videos.js")
        # The only markup writes are the dashboard's own icon and header crumbs.
        self.assertEqual(page.count("innerHTML"), 2)
        self.assertNotIn("insertAdjacentHTML", page)

    def test_the_metadata_switch_starts_on_and_is_sent_with_each_upload(self):
        page = self.read("static/js/dashboard-videos.js")
        self.assertIn('window.localStorage.getItem(REFRESH_KEY) !== "off"', page)
        self.assertIn('node("button", "service-switch")', page)
        self.assertIn("refresh: item.refresh", page)
        self.assertIn(".videos-option {", self.read("static/css/style.css"))

    def test_naming_popup_save_to_paths_and_neutral_icons(self):
        page = self.read("static/js/dashboard-videos.js")
        css = self.read("static/css/style.css")
        self.assertIn('circle("koti-fa-circle-info", "Video naming for metadata", openNaming)', page)
        self.assertIn('dialog("Video naming for metadata"', page)
        self.assertIn('"More extras"', page)
        self.assertIn("more.hidden = true;", page)
        self.assertIn(".videos-names-more[hidden] {\n  display: none;", css)
        for kind in ("extra", "behindthescenes", "deleted", "deletedscene", "featurette", "interview", "scene",
                     "clip", "short", "trailer", "sample", "other"):
            self.assertIn(f"Title (Year)-{kind}.mkv", page)
        self.assertIn("Title (Year) - part a.mkv", page)
        self.assertIn('node("span", "videos-pill-sub", folder?.path || "")', page)
        head = css[css.index(".videos-head > .koti-icon {"):]
        self.assertIn("color: var(--text);", head[:head.index("}")])

    def test_one_window_with_a_folder_menu_whole_window_drop_and_no_new_css(self):
        page = self.read("static/js/dashboard-videos.js")
        css = self.read("static/css/style.css")
        # One card; no Add videos, Jellyfin folders or Catalog cards and no drop box.
        self.assertEqual(page.count('node("section", "videos-card")'), 2)  # the window, and card() for the Security view
        for gone in ('card("koti-fa-plus", "Add videos")', '"Jellyfin folders"', 'card("koti-fa-clapperboard", "Catalog")',
                     "Drag videos here", "videos-drop"):
            self.assertNotIn(gone, page)
        self.assertIn('button("videos-pill", "Upload videos"', page)
        # The title is a menu built from the existing Save to pills and the existing hidden-able list.
        self.assertIn('node("div", "videos-names-more")', page)
        self.assertIn('"Add directory"', page)
        # The whole window takes dropped files and shows the existing highlight.
        self.assertIn('win.addEventListener("drop"', page)
        self.assertIn(".videos-card.is-over {\n  box-shadow: var(--btn-hover-glow);", css)
        self.assertNotIn(".videos-drop", css)
        # The search sits in the footer-coloured band, reusing the Home band's rule.
        self.assertIn(".dashboard-home .dashboard-home-recent,\n.videos-page .videos-band {", css)
        self.assertIn('icon("koti-fa-magnifying-glass")', page)
        # The only new class names are reused ones: every class the new code puts on a node already has a rule.
        for name in ("videos-card", "videos-head", "videos-body", "videos-pill", "videos-pill-path", "videos-pill-label",
                     "videos-pill-sub", "videos-pills", "videos-option", "videos-names", "videos-names-more",
                     "videos-search", "videos-filters", "videos-list", "videos-queue", "videos-band", "videos-muted",
                     "videos-keep"):
            self.assertIn("." + name, css, name)

    def test_sync_is_admin_only_and_talks_only_to_the_syncthing_routes(self):
        page = self.read("static/js/dashboard-videos.js")
        self.assertIn("ui.syncOption.hidden = !admin;", page)
        self.assertIn("state.catalog?.admin", page)
        for route in ('"/syncthing/devices"', "`/syncthing/folders/${state.folder}`", "/syncthing?folder="):
            self.assertIn(route, page)
        self.assertNotIn("8384", page)
        self.assertNotIn("api-key", page.lower())

    def test_the_upload_list_starts_at_the_file_being_sent_not_the_end_of_the_batch(self):
        page = self.read("static/js/dashboard-videos.js")
        self.assertNotIn("queue.slice(-8)", page)
        self.assertIn("queue.findIndex(entry => !entry.done)", page)
        self.assertIn("queue.slice(first, first + 8)", page)
        self.assertIn("of ${queue.length} done", page)

    def test_uploads_run_a_few_at_a_time_below_the_servers_limit(self):
        page = self.read("static/js/dashboard-videos.js")
        library = self.read("subsystems/media/video_library.py")
        limit = int(re.search(r"^MAX_UPLOADS_PER_PERSON = (\d+)", library, re.M).group(1))
        parallel = int(re.search(r"const PARALLEL = (\d+);", page).group(1))
        self.assertGreater(parallel, 1)
        self.assertLess(parallel, limit)
        self.assertIn("sending < PARALLEL", page)
        self.assertIn("entry => !entry.done && !entry.started", page)


if __name__ == "__main__":
    unittest.main()
