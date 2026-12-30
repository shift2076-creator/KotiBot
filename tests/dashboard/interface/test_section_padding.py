import unittest
from pathlib import Path


CSS = (Path(__file__).resolve().parents[3] / "static/css/style.css").read_text(encoding="utf-8")
START = "/* One vertical padding inside every section of every Dashboard card"
BLOCK = CSS[CSS.index(START):]
CARD = ".dashboard-home-block[data-layout-card]"


class SectionPaddingTests(unittest.TestCase):
    def rule(self, selector):
        body = BLOCK[BLOCK.index(f"\n{selector} {{"):]
        return body[:body.index("}")]

    def test_every_section_takes_the_one_value(self):
        self.assertIn("--section-pad: 1rem;", self.rule(CARD))
        card = self.rule(f"{CARD} > .dashboard-home-card")
        self.assertIn("gap: var(--section-pad);", card)
        self.assertIn("padding-block: var(--section-pad);", card)
        self.assertIn("padding-block: var(--section-pad);", self.rule(f"{CARD} .dashboard-home-recent"))

    def test_the_shelf_pages_are_left_alone(self):
        rules = BLOCK.split("*/", 1)[1]
        self.assertNotIn(".dashboard-home-control-wrap", rules)


if __name__ == "__main__":
    unittest.main()
