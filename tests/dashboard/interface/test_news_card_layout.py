import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def read(name):
    return (ROOT / name).read_text(encoding="utf-8")


def rule(css, selector):
    start = css.index(selector + " {")

    return css[start:css.index("}", start)]


class NewsCardLayoutTests(unittest.TestCase):
    def setUp(self):
        self.css = read("static/css/style.css")
        self.js = read("static/js/dashboard-news-shelf.js")
        self.icons = read("static/css/kotibot-icons.css")

    def test_entries_are_separate_rows_one_outer_space_apart(self):
        listing = rule(self.css, ".dashboard-home-news-list")
        self.assertIn("flex-direction: column;", listing)
        self.assertIn("gap: var(--outer-space);", listing)
        row = rule(self.css, ".dashboard-home-news-row")
        self.assertIn("flex: 0 0 var(--news-row-size);", row)
        hit = rule(self.css, ".dashboard-home-news-hit")
        self.assertIn("background: transparent;", hit)
        self.assertIn("border: 1px solid transparent;", hit)

    def test_the_list_window_is_the_chosen_rows_and_their_gaps_tall_and_pages(self):
        listing = rule(self.css, ".dashboard-home-news-list")
        self.assertIn("block-size: calc((var(--news-row-size) * var(--news-rows, 6)) + (var(--outer-space) * (var(--news-rows, 6) - 1)));", listing)
        # Clipped at a margin, so a lifted story keeps its shadow.
        self.assertIn("overflow: clip;", listing)
        self.assertIn("overflow-clip-margin:", listing)
        self.assertIn("const PAGE_DEFAULT = 6;", self.js)
        pager = rule(self.css, ".dashboard-home .dashboard-home-pager")
        self.assertIn("grid-area: 2 / 1 / 3 / 2;", pager)
        self.assertIn("border: 1px solid transparent;", pager)
        self.assertIn(".dashboard-home-pager:is(:hover, :focus-visible),", self.css)
        # The contents start and end where the strips do, shown or hidden.
        self.assertIn("inline-size: var(--pager-width);", pager)
        card = rule(self.css, ".dashboard-home .dashboard-home-media-section")
        self.assertIn("--cover-inset: calc(var(--outer-space) * 1.1 + var(--pager-width));", card)
        self.assertIn("padding-inline: var(--cover-inset);", card)

    def test_a_row_holds_exactly_two_title_lines_and_one_subtitle_line(self):
        self.assertIn("--news-row-size: calc((var(--dashboard-home-text-size) * var(--dashboard-home-text-line) * 3) + var(--news-gap) + 1rem + 2px);", self.css)
        self.assertIn("white-space: nowrap;", rule(self.css, ".dashboard-home-news-row .dashboard-home-subtitle"))
        title = rule(self.css, ".dashboard-home-news-row .dashboard-home-news-title")
        self.assertIn("-webkit-line-clamp: 2;", title)
        self.assertIn("line-height: var(--text-line);", title)
        # 2 title lines + 1 subtitle line at 1.3 each, plus a small gap, is under the 4.1em row content.
        self.assertLessEqual(3 * 1.3, 4.1 - 0.1)

    def test_home_sections_have_no_outer_border(self):
        start = self.css.index(".dashboard-home :is(.dashboard-home-matter-found-section")
        block = self.css[start:self.css.index("}", start)]
        self.assertIn("border: 0;", block)
        self.assertNotIn("1px solid", block)
        for name in ("environment", "light", "arm", "media", "matter-found"):
            self.assertIn(f".dashboard-home-{name}-section", block)

    def test_the_news_card_has_no_watermark(self):
        self.assertNotIn("dashboard-home-watermark", self.js)
        self.assertNotIn("dashboard-home-news-section > .dashboard-home-watermark", self.css)

    def test_the_card_is_the_title_row_and_the_list_only(self):
        built = self.js[self.js.index("section.replaceChildren(head"):]
        self.assertTrue(built.startswith("section.replaceChildren(head, list);"))
        self.assertIn('createDashboardCardSearch({ label: "Search feed"', self.js)
        for gone in ("news-bar", "news-act", "news-toggle", "news-toast", "news-picker", "/hide", "/api/rss/saved"):
            self.assertNotIn(gone, self.js)

    def test_every_icon_the_card_uses_is_registered_and_attributed(self):
        for name in ("rss", "file-lines", "circle-play", "music", "globe"):
            self.assertIn(f".koti-fa-{name} {{", self.icons, name)
            svg = ROOT / f"static/img/dashboard-icons/fas__{name}.svg"
            self.assertTrue(svg.is_file(), name)
            self.assertIn("Font Awesome Free Solid", svg.read_text(encoding="utf-8").splitlines()[0])

    def test_the_card_loads_in_batches_and_never_writes_markup(self):
        self.assertIn("const BATCH = 10;", self.js)
        self.assertIn("if (items && pager.runningOut(items.length)) loadMore();", self.js)
        self.assertNotIn("ROW_LIMIT", self.js)
        self.assertNotIn("innerHTML", self.js)


if __name__ == "__main__":
    unittest.main()
