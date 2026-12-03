import unittest

from server_core.state import without_readings

SAVED = {'devices': {'a': {'tapo_is_on': True, 'rssi': -50, 'temperature_c': 20.0,
                           'tapo_children': [{'id': '1', 'is_on': False, 'signal_level': 3}]}}}


def changed(**fields):
    return {'devices': {'a': {**SAVED['devices']['a'], **fields}}}


class DeviceReadingWriteTests(unittest.TestCase):
    def test_moving_readings_alone_are_not_a_change(self):
        new = changed(rssi=-61, temperature_c=20.4, tapo_children=[{'id': '1', 'is_on': False, 'signal_level': 1}])
        self.assertEqual(without_readings(new), without_readings(SAVED))

    def test_a_power_change_is_a_change(self):
        for new in (changed(tapo_is_on=False), changed(tapo_children=[{'id': '1', 'is_on': True}])):
            self.assertNotEqual(without_readings(new), without_readings(SAVED))


if __name__ == '__main__':
    unittest.main()
