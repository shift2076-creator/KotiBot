"""Automatic Day and Evening switching: when it runs, what it respects, the API."""
import json
import tempfile
import threading
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from flask import Flask

from server_core.io import flush_json_writes
from subsystems.automations import automations_routes as routes
from subsystems.automations import scene_switch


class EndPass(BaseException):
    pass


def config(**extra):
    base = dict(day=dict(source='sun', time='07:00'), evening=dict(source='time', time='18:00'))
    return scene_switch.clean_config({**base, **extra})


SUN = dict(sunrise='07:08', sunset='16:28')


class RuleTests(unittest.TestCase):
    def due(self, hour, minute, sun=SUN, **extra):
        return scene_switch.due_modes(config(**extra), datetime(2026, 12, 10, hour, minute), sun)

    def test_runs_at_sun_or_set_time(self):
        self.assertEqual(self.due(7, 7), [])
        self.assertEqual(self.due(7, 8), ['day'])
        self.assertEqual(self.due(18, 0), ['evening'])

    def test_missed_or_handled_switch_is_not_replayed(self):
        self.assertEqual(self.due(13, 0), [])
        self.assertEqual(self.due(7, 9, lastRun=dict(day='2026-12-10')), [])
        self.assertEqual(self.due(7, 9, lastRun=dict(day='2026-12-09')), ['day'])

    def test_no_sun_time_means_no_sun_switch(self):
        self.assertEqual(self.due(7, 8, sun={}), [])

    def test_away_and_night_are_respected(self):
        allowed = scene_switch.switch_allowed
        for mode in scene_switch.MODES:
            self.assertFalse(allowed(mode, 'away', True))
            self.assertTrue(allowed(mode, 'day', False))
        self.assertFalse(allowed('day', 'night', False))
        self.assertTrue(allowed('day', 'night', True))
        self.assertFalse(allowed('evening', 'night', True))


class RouteTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(flush_json_writes)
        self.path = Path(folder.name) / 'automations.json'
        self.path.write_text(json.dumps(dict(tapo_day_reset=dict(enabled=True))))
        self.app = Flask(__name__)
        self.home_mode = 'evening'
        self.scene = Mock(return_value=dict(failedCount=0))
        self.app.config.update(
            KOTIBOT_SUN_TIMES=lambda: SUN,
            KOTIBOT_TAPO_RUN_HOME_SCENE=self.scene,
            KOTIBOT_TAPO_LIGHTING_STATE_SNAPSHOT=lambda: dict(activeSchemes=dict(home=self.home_mode)),
        )
        bulb = dict(deviceID='tapo:a', clientName='a', provisioned=True, clientRole=['TAPO'],
                    tapo_kind='bulb', tapo_supports_power=True)
        context = dict(
            automation_state_file=self.path, state_lock=threading.RLock(), clients={'tapo:a': bulb},
            client_role_cam='CAM', client_role_dss='DSS', client_role_key='KEY', client_role_tapo='TAPO',
            client_has_role=lambda c, role: role in c.get('clientRole', []),
            snapshot_client=dict, save_state=Mock(), clean_zone_name=str, now_epoch=lambda: 1)
        wake = SimpleNamespace(clear=Mock(), set=Mock(), wait=Mock(side_effect=EndPass))
        self.now = datetime(2026, 12, 10, 6, 0)
        clock = SimpleNamespace(now=lambda: self.now)
        patches = [patch.object(routes, 'Event', return_value=wake), patch.object(routes, 'datetime', clock)]
        for item in patches:
            item.start()
            self.addCleanup(item.stop)
        routes.register_automation_routes(self.app, context)
        self.client = self.app.test_client()

    def save(self, **extra):
        body = dict(day=dict(source='sun', time='07:00'), evening=dict(source='off', time='18:00'),
                    overrideNight=False)
        return self.client.post('/api/automations/scene-switch', json={**body, **extra})

    def run_pass(self):
        with self.assertRaises(EndPass):
            self.app.config['KOTIBOT_AUTOMATIONS_LOOP']()

    def stored(self):
        flush_json_writes()
        return json.loads(self.path.read_text())

    def test_save_reports_sun_times_and_drops_the_old_reset(self):
        data = self.save().get_json()
        self.assertEqual(data['sun'], SUN)
        self.assertEqual(data['day']['source'], 'sun')
        self.assertNotIn('tapo_day_reset', self.stored())

    def test_bad_values_are_refused(self):
        self.assertEqual(self.save(day=dict(source='noon', time='07:00')).status_code, 400)
        self.assertEqual(self.save(day=dict(source='time', time='25:00')).status_code, 400)

    def test_day_scene_runs_once(self):
        self.save()
        self.now = datetime(2026, 12, 10, 7, 8)
        self.run_pass()
        self.run_pass()
        self.scene.assert_called_once()
        commands, mode = self.scene.call_args.args
        self.assertEqual(mode, 'day')
        self.assertEqual({c['deviceID'] for c in commands}, {'tapo:a'})

    def test_night_holds_unless_override_is_on(self):
        self.home_mode = 'night'
        self.save()
        self.now = datetime(2026, 12, 10, 7, 8)
        self.run_pass()
        self.scene.assert_not_called()
        self.now = datetime(2026, 12, 10, 6, 0)
        self.save(overrideNight=True)
        self.now = datetime(2026, 12, 11, 7, 8)
        self.run_pass()
        self.scene.assert_called_once()

    def test_choosing_a_time_already_past_waits_for_tomorrow(self):
        self.now = datetime(2026, 12, 10, 7, 15)
        self.save()
        self.run_pass()
        self.scene.assert_not_called()


class ScenePathTests(unittest.TestCase):
    def test_a_scheduled_scene_uses_the_dashboard_scene_path_without_a_request(self):
        from tests.devices.tapo.test_tapo_dashboard_commands import TapoDashboardCommandTests
        fixture = TapoDashboardCommandTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)

        result = fixture.app.config['KOTIBOT_TAPO_RUN_HOME_SCENE'](
            [dict(deviceID='tapo:plug', action='on')], 'day')

        self.assertTrue(result['ok'])
        self.assertEqual(result['activeSchemes']['home'], 'day')
        fixture.scene_mock.assert_awaited_once()


if __name__ == '__main__':
    unittest.main()
