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
        self.assertIn('node("span", "videos-pill-sub", folder.path || "")', page)
        head = css[css.index(".videos-head > .koti-icon {"):]
        self.assertIn("color: var(--text);", head[:head.index("}")])
        drop = css[css.index(".videos-drop > .koti-icon {"):]
        self.assertIn("color: var(--text);", drop[:drop.index("}")])

    def test_sync_card_is_admin_only_and_manages_only_the_key(self):
        page = self.read("static/js/dashboard-videos.js")
        css = self.read("static/css/style.css")
        self.assertIn('card("koti-fa-rotate", "Sync to folder")', page)
        self.assertIn("ui.syncCard.hidden = !admin;", page)
        self.assertIn('api("/sync-key"', page)
        self.assertNotIn("/sync/", page)  # the signed helper routes are never called from the browser
        self.assertIn("showKey(key)", page)
        self.assertIn(".videos-secret {", css)
        self.assertEqual(page.count("innerHTML"), 2)


if __name__ == "__main__":
    unittest.main()
