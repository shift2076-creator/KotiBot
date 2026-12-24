import unittest
from pathlib import Path


CSS = (Path(__file__).resolve().parents[3] / "static/css/style.css").read_text(encoding="utf-8")


class SmartHomeFilterTests(unittest.TestCase):
    def test_a_filter_outranks_the_rule_that_shows_camera_and_sensor_rows(self):
        shown = CSS.index(":is(.room-sensor-row, .room-camera-row):not([hidden]):not(:empty) {")
        for filter_id, row in (("monitor", "camera"), ("controls", "control"), ("sensors", "sensor")):
            rule = CSS.index(
                'body[data-dashboard-page="smarthome"][data-dashboard-render][data-smart-home-filter="%s"] '
                "#clientCards.room-dashboard .room-card-row:not(.room-%s-row)" % (filter_id, row))
            # Equal specificity, so the filter has to come later.
            self.assertGreater(rule, shown)


class TwoLayerIconTests(unittest.TestCase):
    def test_the_thermometer_layers_share_one_inset_in_a_device_circle(self):
        start = CSS.index(".status-area > .koti-icon:first-child::after {")
        rule = CSS[start:CSS.index("}", start)]
        self.assertIn("inset: calc((var(--control-size) - var(--circle-glyph-size)) / 2);", rule)


class FooterMarkTests(unittest.TestCase):
    def test_the_home_mark_leaves_room_for_its_name_in_a_tile(self):
        self.assertIn('.aside-link[data-aside="home"] .aside-circle { inline-size: calc(3.75rem * var(--text-scale));', CSS)
        self.assertIn("block-size: calc(6.625rem * var(--text-scale));", CSS)


if __name__ == "__main__":
    unittest.main()
