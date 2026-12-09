import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


class AppearancePopupsTests(unittest.TestCase):
    def setUp(self):
        self.render = read("static/js/dashboard-render.js")
        self.actions = read("static/js/dashboard-actions.js")
        self.events = read("static/js/dashboard-events.js")
        self.state = read("static/js/dashboard-state.js")
        self.style = read("static/css/style.css")
        self.modals = read("static/css/modals.css")

    def test_smart_home_tile_drops_view_and_shows_split_boxes_when_separate(self):
        self.assertIn('label: "Smart Home", valueId: "dashboardSmartHomeViewToggleLabel"', self.render)
        self.assertNotIn('label: "Smart Home View"', self.render)
        self.assertIn('icon: "koti-icon-grid-split"', self.render)
        self.assertIn('combined ? "koti-fa-table-cells-large" : "koti-icon-grid-split"', self.actions)
        self.assertTrue((ROOT / "static/img/dashboard-icons/koti__grid-split.svg").is_file())
        self.assertIn(
            '.koti-icon-grid-split { --koti-icon-url: url("../img/dashboard-icons/koti__grid-split.svg"); }',
            read("static/css/kotibot-icons.css"),
        )

    def test_text_size_has_four_stops_with_accessible_largest(self):
        self.assertIn('[["small", "Small"], ["normal", "Normal"], ["large", "Large"], ["accessible", "Accessible"]]', self.actions)
        self.assertIn('["small", "normal", "large", "accessible"]', self.state)
        for size, scale in (("small", ".875"), ("large", "1.25"), ("accessible", "1.5")):
            self.assertRegex(self.style, rf'data-dashboard-text-size="{size}"\] {{ --dashboard-font-scale: {re.escape(scale)}; }}')
        self.assertIn("--dashboard-font-scale: 1;", self.style)
        self.assertIn('type="range" min="0" max="3" step="1"', self.render)

    def test_tiles_open_popups_and_every_popup_can_close(self):
        for action in ("show-dashboard-text-size", "hide-dashboard-text-size",
                       "show-dashboard-theme", "hide-dashboard-theme", "set-dashboard-theme"):
            self.assertIn(f'"{action}"', self.events)
        for modal, hide in (("dashboardTextSizeModal", "hideDashboardTextSize"), ("dashboardThemeModal", "hideDashboardTheme")):
            self.assertIn(f'["{modal}", "{hide}"]', self.events)
            self.assertIn(f'id="{modal}"', self.render)
            self.assertIn(f"window.{hide} = ", self.actions)
        self.assertNotIn("dashboardTextSizeModal", read("static/js/dashboard-settings-pages.js"))

    def test_theme_tile_colours_match_the_theme_stylesheets(self):
        dark, light = read("static/css/theme-dark.css"), read("static/css/theme-light.css")

        def base(css):
            return (re.search(r"--dashboard-home-bg: (#\w+);", css).group(1),
                    re.search(r"--dashboard-aside-bg: (#\w+);", css).group(1),
                    re.search(r"--text: (#\w+);", css).group(1))

        def shade(css, name):
            m = re.search(rf'data-shade="{name}"\] {{ --dashboard-home-bg: (#\w+); --dashboard-aside-bg: (#\w+); }}', css)
            return m.group(1), m.group(2)

        expected = {"black": base(dark), "white": base(light)}
        for name in ("charcoal", "graphite", "grey"):
            expected[name] = (*shade(dark, name), base(dark)[2])
        expected["silver"] = (*shade(light, "silver"), base(light)[2])

        for name, (page, card, text) in expected.items():
            rule = re.search(rf'data-swatch="{name}"\] {{ --swatch-page: (#\w+); --swatch-card: (#\w+); --swatch-text: (#\w+); }}', self.modals)
            self.assertEqual(rule.groups(), (page, card, text), name)

    def test_restart_server_is_not_red_and_system_is_the_last_group(self):
        self.assertNotIn("settings-tile-danger", self.render + self.modals)
        self.assertNotIn("danger: true", self.render)
        names = re.findall(r'dashboardSettingsGroupHtml\("([^"]+)"', self.render)
        self.assertEqual(names[-1], "System")
        self.assertNotIn("Server", names)

    def test_every_fixed_text_size_follows_the_text_size_setting(self):
        # A fixed rem or px font size ignores the slider; only the page root, the cover-letter placeholder
        # and icon glyph sizes may stay fixed.
        allowed = {":root", ".dashboard-home-media-initial", ".appearance-theme-check"}
        for name, css in (("style.css", self.style), ("modals.css", self.modals)):
            lines = css.splitlines()
            for i, line in enumerate(lines):
                if "font-size" not in line or "dashboard-font-scale" in line or "var(" in line:
                    continue
                if not re.search(r"[\d.]+(rem|px|pt)\b", line):
                    continue
                j = i
                while j > 0 and "{" not in lines[j]:
                    j -= 1
                self.assertIn(lines[j].split("{")[0].strip(), allowed, f"{name}:{i + 1} {line.strip()}")
        self.assertIn("--dashboard-home-text-size: calc(.85rem * var(--dashboard-font-scale));", self.style)

    def test_apps_tile_uses_the_android_icon(self):
        self.assertIn('icon: "koti-fab-android", label: "Apps"', self.render)
        self.assertTrue((ROOT / "static/img/dashboard-icons/fab__android.svg").is_file())
        self.assertIn(
            '.koti-fab-android { --koti-icon-url: url("../img/dashboard-icons/fab__android.svg"); }',
            read("static/css/kotibot-icons.css"),
        )


if __name__ == "__main__":
    unittest.main()
