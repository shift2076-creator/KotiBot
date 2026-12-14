import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from flask import Flask

from subsystems.security.security_routes import request_policy
from subsystems.services import services_host as host
from subsystems.services.routes import register_services_routes


class FakeSecurity:
    role = 'admin'

    def dashboard_session_role(self):
        return self.role

    def dashboard_session_email(self):
        return 'a@example.com'

    def audit(self, *args, **kwargs):
        pass


class RouteTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.jobs = Path(temporary.name)
        (self.jobs / '.state').mkdir()
        (self.jobs / '.runs').mkdir()
        patch = mock.patch.dict(os.environ, {'KOTIBOT_JOBS_DIR': str(self.jobs)})
        patch.start()
        self.addCleanup(patch.stop)
        app, self.security = Flask(__name__), FakeSecurity()
        register_services_routes(app, self.security)
        self.client = app.test_client()

    def publish(self):
        (self.jobs / host.STATUS).write_text(json.dumps(
            {'services': {'arcade': {'state': 'on', 'name': 'games', 'port': 9000}}}))

    def test_changes_are_admin_only(self):
        self.assertEqual(request_policy('POST', '/api/services/manage/arcade'), 'admin')
        self.assertEqual(request_policy('POST', '/api/services/manage'), 'admin')
        self.assertEqual(request_policy('GET', '/api/services'), 'dashboard')

    def test_nothing_is_offered_until_the_pi_helper_has_answered(self):
        self.assertFalse(self.client.get('/api/services').json['manage'])
        self.assertEqual(self.client.post('/api/services/manage/arcade', json={'op': 'off'}).status_code, 503)

    def test_one_request_waits_for_the_pi_at_a_time(self):
        self.publish()
        self.assertEqual(self.client.get('/api/services').json['services'][0]['sub'], 'games')
        first = self.client.post('/api/services/manage/arcade', json={'op': 'off'})
        self.assertEqual(first.status_code, 202)
        self.assertEqual(json.loads((self.jobs / host.REQUEST).read_text())['op'], 'off')
        self.assertEqual(self.client.post('/api/services/manage/arcade', json={'op': 'on'}).status_code, 409)

    def test_the_public_address_only_reads(self):
        self.publish()
        reply = self.client.post('/api/services/manage/arcade', json={'op': 'off'}, base_url='https://kotibot.app')
        self.assertEqual(reply.status_code, 403)
        self.assertFalse(self.client.get('/api/services', base_url='https://kotibot.app').json['manage'])

    def test_a_locked_address_is_refused(self):
        self.publish()
        reply = self.client.post('/api/services/manage/photos', json={'op': 'edit', 'name': 'x', 'port': 9000})
        self.assertEqual(reply.json['error'], 'address_locked')


if __name__ == '__main__':
    unittest.main()
