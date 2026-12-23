import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]


class HomeWatermarkIconTests(unittest.TestCase):
    def test_rss_icon_exists_and_is_registered(self):
        css = (ROOT / "static/css/kotibot-icons.css").read_text(encoding="utf-8")
        svg = ROOT / "static/img/dashboard-icons/fas__rss.svg"
        self.assertTrue(svg.is_file())
        self.assertIn("Font Awesome Free Solid", svg.read_text(encoding="utf-8"))
        self.assertIn('.koti-fa-rss { --koti-icon-url: url("../img/dashboard-icons/fas__rss.svg"); }', css)


class HomeBackgroundTests(unittest.TestCase):
    def setUp(self):
        self.style = (ROOT / "static/css/style.css").read_text(encoding="utf-8")
        self.dark = (ROOT / "static/css/theme-dark.css").read_text(encoding="utf-8")
        self.light = (ROOT / "static/css/theme-light.css").read_text(encoding="utf-8")

    def test_dark_theme_sets_a_black_page_and_card_colour(self):
        self.assertIn("--dashboard-home-bg: #000;", self.dark)
        self.assertNotIn("--dashboard-home-card-bg", self.dark)
        self.assertIn("--dashboard-aside-bg: #030707;", self.dark)

    def test_the_light_base_matches_the_light_theme(self):
        self.assertIn("--dashboard-home-bg: #c5cece;", self.light)

    def test_each_theme_has_the_owners_three_backgrounds_and_the_footer_takes_its_own(self):
        for theme, page, card, footer in (
            ("black", "#0e0e0e", "#000000", "#000000"),
            ("dark", "#060606", "#181e1e", "#0c1313"),
            ("subdued", "#464c4c", "#2f3737", "#252c2c"),
            ("light", "#c5cece", "#e4e7e7", "#252c2c"),
        ):
            css = (ROOT / f"static/css/themes/{theme}.css").read_text(encoding="utf-8")
            self.assertIn(f"--dashboard-home-bg: {page};", css)
            self.assertIn(f"--dashboard-aside-bg: {card};", css)
            self.assertIn(f"--dashboard-footer-bg: {footer};", css)
        aside = self.style[self.style.index("\n.dashboard-aside {"):]
        self.assertIn("background: var(--dashboard-footer-bg, var(--dashboard-aside-bg));", aside[:aside.index("}")])

    def test_light_keeps_its_band_and_lightens_the_header_and_footer_text(self):
        light = (ROOT / "static/css/themes/light.css").read_text(encoding="utf-8")
        self.assertIn("--dashboard-band-bg: #a7b4b4;", light)
        self.assertIn(':root[data-shade="light"] :is(.dashboard-standard-header, .dashboard-aside) {', light)

    def test_recently_added_is_a_footer_coloured_band_with_no_line_above(self):
        band = self.style[self.style.index("\n.dashboard-home .dashboard-home-recent,\n.videos-page .videos-band {"):]
        self.assertIn("background: var(--dashboard-band-bg, var(--dashboard-footer-bg, var(--dashboard-aside-bg)));",
                      band[:band.index("}")])
        self.assertNotIn("dashboard-home-library-rule", self.style)
        for name in ("media", "arcade", "jukebox", "library", "photos"):
            source = (ROOT / f"static/js/dashboard-{name}-shelf.js").read_text(encoding="utf-8")
            self.assertNotIn("dashboard-home-library-rule", source)

    def test_the_media_cards_share_one_vertical_spacing(self):
        shared = self.style[self.style.index(":is(.dashboard-home-library-section, [data-home-media-shelf]) {"):]
        self.assertIn("padding-block-end: calc(var(--outer-space) * 2);", shared[:shared.index("}")])
        band = self.style[self.style.index("\n.dashboard-home .dashboard-home-recent,\n.videos-page .videos-band {"):]
        self.assertIn("padding: calc(var(--outer-space) * 2) var(--cover-inset);", band[:band.index("}")])
        for rule in (".dashboard-home-media-section.dashboard-home-library-section {",
                     ".dashboard-home-media-section[data-home-media-shelf] {"):
            for part in self.style.split(rule)[1:]:
                self.assertNotIn("padding-block-end", part[:part.index("}")])

    def test_home_uses_the_tokens_with_fallbacks(self):
        self.assertIn("body:has(.dashboard-home) {\n  --page-bg: var(--dashboard-home-bg, var(--background));\n  background: var(--page-bg);", self.style)
        self.assertIn("background: var(--dashboard-home-card-bg, var(--dashboard-aside-bg));", self.style)


class WatermarkColourAndTitleSpaceTests(unittest.TestCase):
    def setUp(self):
        self.style = (ROOT / "static/css/style.css").read_text(encoding="utf-8")

    def rule(self, selector):
        start = self.style.index("\n" + selector + " {")
        return self.style[start:self.style.index("}", start)]

    def test_watermarks_take_the_palette_hues(self):
        for name, hue in (("scenes", "yellow-5"), ("security", "red-5")):
            self.assertIn(f"background: hsl(from var(--{hue}) h var(--watermark-s) var(--watermark-l));",
                          self.rule(f".dashboard-home-watermark-{name}"))
        self.assertNotIn(".dashboard-home-watermark-library", self.style)
        for base, light in (("dark", "25%"), ("light", "75%")):
            css = (ROOT / f"static/css/theme-{base}.css").read_text(encoding="utf-8")
            self.assertIn(f"--watermark-s: 20%;\n  --watermark-l: {light};", css)

    def test_each_theme_carries_the_owners_watermark_numbers(self):
        for theme, lines in (
            ("black", ["s: 42%", "l: 5%"]),
            ("dark", ["s: 10%", "l: 15%"]),
            ("subdued", ["s: 5%", "l: 25%", "teal-s: 10%", "purple-s: 10%"]),
            ("light", ["s: 20%", "l: 87%", "green-l: 86%", "teal-l: 86%"]),
        ):
            css = (ROOT / f"static/css/themes/{theme}.css").read_text(encoding="utf-8")
            found = [line.strip() for line in css.splitlines() if line.strip().startswith("--watermark-")]
            self.assertEqual(found, [f"--watermark-{line};" for line in lines], theme)

    def test_game_icons_alternate_teal_and_purple(self):
        source = (ROOT / "static/js/dashboard-media-shelf.js").read_text(encoding="utf-8")
        self.assertIn('const MARK_HUES = ["teal", "purple"];', source)
        self.assertIn("const name = MARK_HUES[(first + index) % MARK_HUES.length];", source)
        self.assertIn('node.style.setProperty("--mark-hue", `var(--${name}-5)`);', source)
        self.assertIn('node.style.setProperty("--mark-l", `var(--watermark-${name}-l, var(--watermark-l))`);', source)


class TitleOnlyCardSpaceTests(unittest.TestCase):
    def setUp(self):
        self.style = (ROOT / "static/css/style.css").read_text(encoding="utf-8")

    def rule(self, selector):
        start = self.style.index("\n" + selector + " {")
        return self.style[start:self.style.index("}", start)]

    def test_a_title_only_card_and_a_band_under_the_title_have_no_extra_space(self):
        self.assertIn("padding-block-end: var(--outer-space);", self.rule(
            ".dashboard-home .dashboard-home-media-section.dashboard-home-media-section:has(.dashboard-home-nowplaying-head:only-child)"))
        self.assertIn("margin-block-start: 0;", self.rule(".dashboard-home .dashboard-home-nowplaying-head + .dashboard-home-recent"))


class HeaderButtonsAreBareIconsTests(unittest.TestCase):
    def test_header_buttons_are_bare_icons_with_no_visible_label(self):
        style = (ROOT / "static/css/style.css").read_text(encoding="utf-8")
        label = style[style.index(".dashboard-header-nav .smart-home-filter-label {"):]
        self.assertIn("clip-path: inset(50%);", label[:label.index("}")])
        self.assertIn("min-inline-size: 0;", style[style.index(".dashboard-header-nav .smart-home-filter-btn {"):][:200])
        self.assertIn("background: none;", style[style.index(".dashboard-header-nav .smart-home-filter-circle {"):][:120])


class CoverFitAndStripeHueTests(unittest.TestCase):
    def setUp(self):
        self.style = (ROOT / "static/css/style.css").read_text(encoding="utf-8")

    def test_covers_fill_their_box_with_no_letterbox_bars(self):
        self.assertNotIn(".dashboard-home-library-cover .dashboard-home-media-image {\n  object-fit: contain;", self.style)
        self.assertNotIn(".dashboard-home-current-row .dashboard-home-media-image", self.style)
        self.assertNotIn("min-inline-size: 7rem;", self.style)
        base = self.style[self.style.index(".dashboard-home-media-image {"):]
        self.assertIn("object-fit: cover;", base[:base.index("}")])

    def test_the_library_first_letter_goes_once_the_cover_has_loaded(self):
        source = (ROOT / "static/js/dashboard-library-shelf.js").read_text(encoding="utf-8")
        self.assertIn('img.addEventListener("load", () => initial.remove());', source)

    def test_smart_home_stripes_use_the_footer_button_hues(self):
        dark = (ROOT / "static/css/theme-dark.css").read_text(encoding="utf-8")
        light = (ROOT / "static/css/theme-light.css").read_text(encoding="utf-8")
        for value in ("var(--orange-4) 22%", "#592bff 15.7%", "#00ffff 19.7%"):
            self.assertIn(value, dark)
        for value in ("--smart-ctl: var(--orange-1);", "--smart-cam: #bcabfa;", "--smart-sen: #8bd2d2;"):
            self.assertIn(value, light)

    def test_the_wiki_w_is_two_crossing_vs_with_serifs(self):
        svg = (ROOT / "static/img/dashboard-icons/koti__wiki-w.svg").read_text(encoding="utf-8")
        self.assertIn("M74 122L184 404L310 122", svg)
        self.assertIn("M202 122L312 404L438 122", svg)
        self.assertIn("M140 400h88v18h-88z", svg)


class SceneSecurityButtonPaddingTests(unittest.TestCase):
    def test_buttons_keep_inner_padding_over_the_generic_settings_item_rule(self):
        style = (ROOT / "static/css/style.css").read_text(encoding="utf-8")
        self.assertIn(
            ":is(.dashboard-home-pair, .dashboard-home-arming-state-tabs) "
            ":is(.dashboard-home-arm-btn, .dashboard-home-light-btn).settings-item {\n"
            "  padding-block: var(--inner-space);\n}",
            style,
        )


class HomeTitlesAndControlsTests(unittest.TestCase):
    def setUp(self):
        self.render = (ROOT / "static/js/dashboard-render.js").read_text(encoding="utf-8")
        self.media = (ROOT / "static/js/dashboard-media-shelf.js").read_text(encoding="utf-8")
        self.news = (ROOT / "static/js/dashboard-news-shelf.js").read_text(encoding="utf-8")
        self.envjs = (ROOT / "subsystems/environment/static/js/environment-render.js").read_text(encoding="utf-8")
        self.css = (ROOT / "static/css/style.css").read_text(encoding="utf-8")

    def test_no_shelf_carries_a_watermark(self):
        library = (ROOT / "static/js/dashboard-library-shelf.js").read_text(encoding="utf-8")
        for source in (library, self.media, self.news, self.envjs):
            self.assertNotIn("dashboard-home-watermark", source)

    def test_title_icon_and_name_are_one_box_and_match_the_weather_icon_size(self):
        brand = self.css[self.css.index(".dashboard-home .dashboard-home-nowplaying-brand {"):]
        self.assertIn("border: 1px solid transparent;", brand[:brand.index("}")])
        self.assertIn("border-radius: var(--inner-radius);", brand[:brand.index("}")])
        self.assertIn("--dashboard-home-title-icon: calc(1.9rem * var(--text-scale));", self.css)
        self.assertEqual(self.css.count("var(--dashboard-home-title-icon);"), 3)

    def test_no_card_has_a_title_outside_it(self):
        self.assertNotIn("dashboard-home-block-title", self.render)
        self.assertNotIn("dashboard-home-block-title", self.css)
        self.assertNotIn("dashboard-home-section-title", self.envjs)
        self.assertNotIn("dashboard-home-section-head", self.envjs)

    def test_cards_carry_their_title_inside_beside_the_circle(self):
        self.assertIn('<h2 class="dashboard-home-nowplaying-title">Smart Home</h2>',
                      (ROOT / "static/js/dashboard-home-smart.js").read_text(encoding="utf-8"))
        self.assertIn('el("h2", "dashboard-home-nowplaying-title", "Feed")', self.news)
        self.assertIn("koti-fa-rss", self.news)

    def test_home_hovers_share_the_footer_link_look(self):
        shared = self.css[self.css.index(":is(.dashboard-home, .dashboard-home-arming-state-tabs) :is(\n  .dashboard-home-docs-tile:is(:hover"):]
        shared = shared[:shared.index("}")]
        for part in ("docs-tile", "nowplaying-controls", "pager"):
            self.assertIn(part, shared)
        self.assertNotIn("nowplaying-brand", shared)
        footer = self.css[self.css.index(".aside-link:hover,"):]
        footer = footer[:footer.index("}")]
        for line in ("background: var(--tapo-card-menu-hover-bg);", "border-color: var(--tapo-card-menu-hover-border);"):
            self.assertIn(line, footer)
        self.assertIn("border: 1px solid var(--tapo-card-menu-hover-border);", shared)
        self.assertIn("border-radius: var(--inner-radius);", shared)

    def test_a_hidden_card_hides_its_block(self):
        self.assertIn(".dashboard-home-block:has(> .dashboard-home-card[hidden]) {\n  display: none;", self.css)

    def test_now_playing_tile_has_no_watermark(self):
        self.assertNotIn("koti-fa-film", self.media)

    def test_sections_keep_an_accessible_name(self):
        for label in ("News", "Continue watching"):
            self.assertIn(f'aria-label="{label}"', self.render)
        self.assertIn('aria-label="Open weather and conditions"', self.render)
        self.assertIn('aria-label="Smart Home"', (ROOT / "static/js/dashboard-home-smart.js").read_text(encoding="utf-8"))

    def test_scenes_and_security_stay_stacked_at_every_width(self):
        # Only the weather readings may widen with the column.
        for block in self.css.split("@container home-column (min-width:")[1:]:
            self.assertNotIn(".dashboard-home-pair", block[:block.index("\n}")])

    def test_scenes_and_security_are_one_smart_home_card_with_a_picker_each(self):
        smart = (ROOT / "static/js/dashboard-home-smart.js").read_text(encoding="utf-8")
        self.assertIn('<div class="dashboard-home-block" data-layout-card="smarthome">', self.render)
        self.assertNotIn('class="dashboard-home-pair"', self.render)
        self.assertIn('action: "set-home-light-mode"', smart)
        self.assertIn('action: "set-home-arm-mode"', smart)
        # The title band keeps the footer colour, so the orange logo stands out.
        block = self.css[self.css.index("\n.dashboard-home .dashboard-home-smart-section {"):]
        self.assertNotIn("--home-head-bg", block[:block.index("}")])
        # An account without Smart Home controls does not get the card.
        self.assertIn('[data-dashboard-action="aside-render-controls"], [data-layout-card="smarthome"]', self.css)

    def test_modal_mode_selectors_keep_their_own_layout(self):
        # The pair rules are scoped to the Home pair; the shared button rules stay column based.
        shared = self.css[self.css.index(".dashboard-home-arm-btn,\n.dashboard-home-light-btn {\n  flex: 0 0"):]
        self.assertIn("flex-direction: column;", shared[:shared.index("}")])

    def test_one_spacing_value_between_sections_and_at_the_screen_edge(self):
        home = self.css[self.css.index("\n.dashboard-home {"):]
        home = home[:home.index("}")]
        self.assertIn("gap: var(--outer-space);", home)
        self.assertIn("padding: 0 var(--outer-space) var(--outer-space);", home)
        self.assertIn("column-gap: var(--outer-space);\n    max-inline-size: none;", self.css)
        pair = self.css[self.css.index(".dashboard-home-pair {"):]
        self.assertIn("gap: var(--outer-space);", pair[:pair.index("}")])


if __name__ == "__main__":
    unittest.main()
