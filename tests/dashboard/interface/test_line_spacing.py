"""Running text takes its line height from one root value."""

import re
import unittest
from pathlib import Path

CSS = Path(__file__).resolve().parents[3] / "static" / "css"


class LineSpacingTests(unittest.TestCase):
    def test_the_root_value_is_one_and_a_half_and_the_body_uses_it(self):
        css = (CSS / "style.css").read_text(encoding="utf-8")
        self.assertIn("--text-line: 1.5;", css)
        self.assertIn("line-height: var(--text-line);", css)
        self.assertIn("--dashboard-home-text-line: var(--text-line);", css)

    def test_no_rule_sets_its_own_tighter_text_spacing(self):
        for name in ("style.css", "modals.css"):
            css = (CSS / name).read_text(encoding="utf-8")
            # 1.4em centres a count inside its round badge.
            self.assertEqual(re.findall(r"line-height:\s*1\.\d+\s*;", css), [], name)


if __name__ == "__main__":
    unittest.main()
