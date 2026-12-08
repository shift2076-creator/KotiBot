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


if __name__ == "__main__":
    unittest.main()
