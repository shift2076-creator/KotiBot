"""Every edit button uses the vertical ellipsis; the pencil is not drawn anywhere."""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


class NoPencilIconTests(unittest.TestCase):
    def test_no_script_draws_the_pencil(self):
        scripts = [*ROOT.glob("static/js/*.js"), *ROOT.glob("subsystems/*/static/js/*.js")]
        self.assertTrue(scripts)
        for script in scripts:
            source = script.read_text(encoding="utf-8")
            self.assertIsNone(re.search(r'dashboardIconHtml\("edit"|koti-fa-pencil', source), script.name)


if __name__ == "__main__":
    unittest.main()
