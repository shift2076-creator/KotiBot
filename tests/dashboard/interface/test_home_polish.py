"""Home polish: subdued title icons and names, the Now playing bar, and Recently added photo spacing."""
import re
import unittest
from pathlib import Path

CSS = (Path(__file__).resolve().parents[3] / "static/css/style.css").read_text()


def rule(selector):
    found = re.findall("\n" + re.escape(selector) + r"\s*\{([^}]*)\}", CSS)
    assert found, selector
    return found[-1]


class HomePolish(unittest.TestCase):
    def test_title_icons_and_names_are_subdued(self):
        brand = rule(".dashboard-home .dashboard-home-nowplaying-brand")
        self.assertIn("--ui-icon-circle-color: var(--muted);", brand)
        self.assertIn("color: var(--muted);", brand)


if __name__ == "__main__":
    unittest.main()
