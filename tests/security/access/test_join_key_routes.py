import importlib.util
import unittest
from pathlib import Path
from threading import Lock

from flask import Flask

from subsystems.security.security_routes import request_policy

ROOT = Path(__file__).resolve().parents[3]


def load_key_routes():
    spec = importlib.util.spec_from_file_location('key_routes', ROOT / 'subsystems/client-android-key/client_android_key_routes.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class JoinKeyRouteTests(unittest.TestCase):
    def test_a_joining_person_can_reach_only_the_key_download_and_count(self):
        for path in ('/get-key-client-app', '/api/join/key-count'):
            self.assertEqual(request_policy('GET', path), 'public')
        self.assertEqual(request_policy('POST', '/api/join/key-count'), 'dashboard')
        self.assertEqual(request_policy('GET', '/get-app'), 'dashboard')

    def test_count_has_only_the_number_of_key_phones(self):
        clients = {'a': {'clientRole': 'KEY', 'name': 'secret'}, 'b': {'clientRole': ['KEY']}, 'c': {'clientRole': 'HOME'}}
        app = Flask(__name__)
        load_key_routes().register_android_key_routes(app, {
            'state_lock': Lock(), 'clients': clients, 'client_role_key': 'KEY',
            'client_has_role': lambda c, role: role in c['clientRole'] if isinstance(c['clientRole'], list) else c['clientRole'] == role,
            'safe_int': int, 'push_queue': None})
        answer = app.test_client().get('/api/join/key-count')
        self.assertEqual(answer.get_json(), {'keys': 2})
        clients['d'] = {'clientRole': 'KEY'}
        self.assertEqual(app.test_client().get('/api/join/key-count').get_json(), {'keys': 3})


if __name__ == '__main__':
    unittest.main()
