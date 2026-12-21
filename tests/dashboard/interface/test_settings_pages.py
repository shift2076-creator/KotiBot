import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


class SettingsPagesTests(unittest.TestCase):
    def setUp(self):
        self.pages = read("static/js/dashboard-settings-pages.js")
        self.render = read("static/js/dashboard-render.js")
        self.css = read("static/css/style.css")
        self.block = self.css[self.css.index("/* Settings pages:"):]

    def test_every_listed_page_is_a_real_window_with_a_real_hide_function(self):
        rows = re.findall(r'^    (\w+Modal): \[[^\]]*"(hide\w+)"\],?$', self.pages, re.M)
        self.assertEqual(len(rows), 23)
        weather = read("subsystems/environment/static/js/environment-render.js")
        actions = read("static/js/dashboard-actions.js") + read("static/js/dashboard-services.js") + read("static/js/dashboard-add-user.js") + weather
        for modal, hide in rows:
            self.assertIn(f'id="{modal}"', self.render + weather)
            self.assertIn(f"window.{hide} = ", actions)

    def test_the_page_host_and_script_are_in_the_template(self):
        template = read("templates/index.html")
        self.assertEqual(template.count('id="sectionSettings"'), 1)
        self.assertIn("js/dashboard-settings-pages.js", template)

    def test_crumbs_lead_back_through_settings(self):
        self.assertIn('data-dashboard-action="settings-crumb"', self.render)
        self.assertIn('["KotiBot", "Settings", "Videos"]', read("static/js/dashboard-videos.js"))

    def test_a_page_has_no_glass_and_is_a_centred_column(self):
        self.assertIn(".modal.settings-page::before,", self.block)
        self.assertIn("max-inline-size: 60rem;", self.block)
        self.assertIn("margin-inline: auto;", self.block)
        self.assertIn('classList.remove("modal-open")', self.pages)


if __name__ == "__main__":
    unittest.main()
