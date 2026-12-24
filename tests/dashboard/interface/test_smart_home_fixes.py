import unittest
from pathlib import Path


CSS = (Path(__file__).resolve().parents[3] / "static/css/style.css").read_text(encoding="utf-8")


class TwoLayerIconTests(unittest.TestCase):
    def test_the_thermometer_layers_share_one_inset_in_a_device_circle(self):
        start = CSS.index(".status-area > .koti-icon:first-child::after {")
        rule = CSS[start:CSS.index("}", start)]
        self.assertIn("inset: calc((var(--control-size) - var(--circle-glyph-size)) / 2);", rule)


if __name__ == "__main__":
    unittest.main()
