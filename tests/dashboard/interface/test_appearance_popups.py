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
        sizes = {"small": ("10", "14"), "large": ("14", "16"), "accessible": ("16", "18")}
        for size, (text, title) in sizes.items():
            m = re.search(rf'data-dashboard-text-size="{size}"\] {{ --dashboard-text-size: ([\d.]+)rem; --dashboard-title-size: ([\d.]+)rem; }}', self.style)
            self.assertEqual((float(m.group(1)) * 16, float(m.group(2)) * 16), (float(text), float(title)), size)
        self.assertIn("--dashboard-text-size: .75rem;", self.style)
        self.assertIn("--dashboard-title-size: 1rem;", self.style)
        self.assertNotIn("dashboard-font-scale", self.style)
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

    def test_colour_chooser_sits_beside_theme_and_saves_the_primary(self):
        for action in ("show-dashboard-color", "hide-dashboard-color", "set-dashboard-color"):
            self.assertIn(f'"{action}"', self.events)
        self.assertIn('["dashboardColorModal", "hideDashboardColor"]', self.events)
        self.assertIn('id="dashboardColorModal"', self.render)
        self.assertIn('label: "Colour", valueId: "dashboardColorToggleLabel"', self.render)
        self.assertIn('localStorage.setItem("dashboardPrimary", primary);', self.actions)
        self.assertIn('window.DASHBOARD_PRIMARIES = { teal: "Teal", purple: "Purple", red: "Red", green: "Green", orange: "Orange" };', self.state)
        self.assertIn("root.dataset.primary = dashboardPrimary();", self.state)
        self.assertIn('dataset.primary = localStorage.getItem("dashboardPrimary") || "teal";', read("templates/index.html"))
        for primary in ("teal", "purple", "red", "green", "orange"):
            self.assertIn(f'.appearance-theme-card[data-swatch="primary-{primary}"]', self.modals)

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

    def test_the_dashboard_has_two_text_sizes_and_one_face(self):
        # Owner rule: Standard and Title/Hero only, both following the Text Size setting; no other
        # font size, no font-family except the body's, no letter-spacing. Icon glyph and root sizes are not text.
        icon_rules = {".settings-room-order-btn .koti-icon", ".tapo-light-scheme-favorite, .tapo-light-scheme-settings",
                      ".appearance-theme-check", ".ui-icon-circle", ":root"}
        families = 0
        for name, css in (("style.css", self.style), ("modals.css", self.modals), ("theme-dark.css", read("static/css/theme-dark.css")),
                          ("theme-light.css", read("static/css/theme-light.css"))):
            lines = css.splitlines()
            for i, line in enumerate(lines):
                where = f"{name}:{i + 1} {line.strip()}"
                self.assertNotIn("letter-spacing", line, where)
                if "font-family" in line:
                    families += 1
                    self.assertIn("Verdana", line, where)
                if "font-size:" not in line:
                    continue
                if "var(--dashboard-title-size)" in line or "var(--dashboard-text-size)" in line:
                    continue
                j = i
                while j > 0 and "{" not in lines[j]:
                    j -= 1
                head = " ".join(lines[k].strip() for k in range(max(0, j - 3), j + 1))
                self.assertTrue(
                    "var(--icon-size)" in line or any(head.rstrip("{ ").endswith(rule) for rule in icon_rules),
                    where,
                )
        self.assertEqual(families, 1)

    def test_bold_text_stays_bold_at_every_text_size(self):
        # The larger modes once forced font-weight 400 on everything; no weight may depend on the size setting.
        for css in (self.style, self.modals):
            for block in re.findall(r"[^{}]*data-dashboard-text-size[^{}]*\{[^}]*\}", css):
                self.assertNotIn("font-weight", block)

    def test_apps_tile_uses_the_android_icon(self):
        self.assertIn('icon: "koti-fab-android", label: "Apps"', self.render)
        self.assertTrue((ROOT / "static/img/dashboard-icons/fab__android.svg").is_file())
        self.assertIn(
            '.koti-fab-android { --koti-icon-url: url("../img/dashboard-icons/fab__android.svg"); }',
            read("static/css/kotibot-icons.css"),
        )


if __name__ == "__main__":
    unittest.main()
