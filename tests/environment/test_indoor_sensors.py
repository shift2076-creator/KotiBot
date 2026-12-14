"""The snapshot lists one indoor entry per physical sensor, not one per Matter endpoint."""
import tempfile
import unittest
from pathlib import Path

from flask import Flask

from server_core.io import flush_json_writes

from subsystems.environment import environment_routes as er


def endpoint(number, room, **reading):
    return {
        "deviceID": f"matter:1:{number}", "source": "matter", "clientName": "Tapo T310",
        "matter_node_id": "1", "matter_endpoint": str(number), "matter_product_name": "Tapo T310",
        "matter_serial_number": "", "zone_name": room, **reading,
    }


class IndoorSensorTests(unittest.TestCase):
    def devices(self, clients):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(flush_json_writes)
        root = Path(tmp.name)
        handlers = er.register_environment_routes(Flask(__name__), {
            "state_file": root / "env.json", "matter_state_file": root / "matter.json",
            "now_epoch": lambda: 1})
        return handlers["snapshot"](clients)["indoor"]["devices"]

    def rooms(self, clients):
        return [(d["zone_name"], d["temperature_f"], d["humidity_percent"]) for d in self.devices(clients)]

    def test_two_hub_sensors_on_four_endpoints_are_two_entries(self):
        self.assertEqual(self.rooms([
            endpoint(7, "Bedroom", humidity_percent=67),
            endpoint(3, "Living Room", temperature_c=23),
            endpoint(6, "Bedroom", temperature_c=20),
            endpoint(4, "Living Room", humidity_percent=58),
        ]), [("Bedroom", 68.0, 67), ("Living Room", 73.4, 58)])

    def test_the_zone_set_on_either_endpoint_names_the_sensor(self):
        self.assertEqual(self.rooms([
            endpoint(3, "", temperature_c=20),
            endpoint(4, "Office", humidity_percent=40),
        ]), [("Office", 68.0, 40)])

    def test_endpoints_that_are_not_neighbours_stay_apart(self):
        self.assertEqual(len(self.devices([
            endpoint(3, "A", temperature_c=20),
            endpoint(6, "B", humidity_percent=40),
        ])), 2)


if __name__ == "__main__":
    unittest.main()
