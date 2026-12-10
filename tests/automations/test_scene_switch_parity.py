"""The server's Day/Evening commands match the dashboard's, command for command."""
import json
import shutil
import subprocess
import unittest
from pathlib import Path

from subsystems.automations.scene_switch import scene_commands

HARNESS = Path(__file__).with_name('scene_parity_harness.js')


def client(device_id, kind, room, **extra):
    return dict(deviceID=device_id, clientName=device_id, provisioned=True, clientRole=['TAPO'],
                tapo_kind=kind, tapo_is_bulb=kind == 'bulb', zone_name=room, tapo_supports_power=True,
                **extra)


HOME = [
    client('tapo:colour', 'bulb', 'Den', tapo_supports_brightness=True, tapo_supports_color=True),
    client('tapo:white', 'bulb', 'Den', tapo_supports_brightness=True, tapo_supports_color=False,
           tapo_supports_color_temp=True),
    client('tapo:strip', 'lightstrip', 'Office'),
    client('tapo:alone', 'bulb', 'Office', tapo_room_power=False),
    client('tapo:fan', 'plug', 'Den', tapo_room_power=True),
    client('tapo:kettle', 'plug', 'Kitchen'),
    client('tapo:camera', 'camera', 'Den'),
    client('tapo:power', 'outlet_extender', 'Hall', tapo_children=[
        dict(id='a', alias='Night light', position=1),
        dict(id='b', alias='Printer', position=2, tapo_room_power=True),
        dict(id='c', alias='Router', position=3),
    ]),
    {**client('tapo:new', 'bulb', 'Den'), 'provisioned': False},
]

STATE = {
    'schemes': {
        'room:tapo:colour,tapo:white': [dict(mode='day', preset=dict(brightness=55, colorTemperature=4100,
                                                                     whiteSaturation=3))],
        'device:tapo:colour': [dict(mode='evening', preset=dict(brightness=30, hue=20, saturation=70))],
    },
    'modeConfig': {
        'day': {'room:Office': {'power': 'on', 'preset': 'movie'}, 'device:tapo:fan': 'on',
                'device:tapo:kettle': 'off', 'room:Hall': 'on'},
        'evening': {'room:Den': 'evening', 'device:tapo:alone': 'nightlight',
                    'device:tapo:power::c': 'off', 'room:Hall': 'ignore'},
    },
}


def ordered(commands):
    return sorted(json.dumps(command, sort_keys=True) for command in commands)


@unittest.skipUnless(shutil.which('node'), 'node is not installed')
class SceneParityTests(unittest.TestCase):
    def test_server_matches_dashboard(self):
        for mode in ('day', 'evening'):
            for state in (STATE, {}):
                with self.subTest(mode=mode, configured=bool(state)):
                    browser = subprocess.run(
                        ['node', str(HARNESS)], input=json.dumps(dict(clients=HOME, state=state, mode=mode)),
                        capture_output=True, text=True, check=True, timeout=60)
                    server = scene_commands(HOME, state, mode)
                    self.assertTrue(server)
                    self.assertEqual(ordered(server), ordered(json.loads(browser.stdout)))


if __name__ == '__main__':
    unittest.main()
