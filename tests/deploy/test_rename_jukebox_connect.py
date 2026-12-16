import importlib.util
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

DEPLOY = Path(__file__).resolve().parents[2] / 'deploy/stack/kotibot'
sys.path.insert(0, str(DEPLOY))
spec = importlib.util.spec_from_file_location('rename_jukebox_connect', DEPLOY / 'rename_jukebox_connect.py')
rename = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rename)

OLD = 'pivault-provisioner-1'
NATIVE = {'navidrome': {'admin_username': OLD, 'admin_password': 'pw', 'origin': 'http://navidrome:4533/music'},
          'lychee': {'admin_token': 't'}}


class Navidrome:
    """A stand-in: one administrator, renamed by PUT; `refuse_new` makes the renamed login fail."""
    def __init__(self, refuse_new=False, other=()):
        self.name, self.refuse_new, self.other, self.puts = OLD, refuse_new, other, []

    def __call__(self, method, url, body=None, headers=None, form=False):
        path = url.split('/music', 1)[-1]
        if (method, path) == ('POST', '/auth/login'):
            ok = body['username'] == self.name and body['password'] == 'pw'
            if self.refuse_new and body['username'] == rename.NEW_USER:
                ok = False
            return (200, {'token': 't', 'isAdmin': True}) if ok else (401, None)
        if (method, path) == ('GET', '/api/user'):
            return 200, [{'id': 'a1', 'userName': self.name, 'name': 'PiVault provisioning', 'email': ''}] + \
                [{'id': 'b', 'userName': n} for n in self.other]
        if method == 'PUT' and path == '/api/user/a1':
            self.puts.append(body)
            self.name = body['userName']
            return 200, {}
        return 404, None


class RenameTests(unittest.TestCase):
    def test_renames_and_keeps_administrator_rights(self):
        server = Navidrome()
        self.assertEqual(rename.rename(NATIVE, send=server), OLD)
        self.assertEqual(server.name, 'kotibot-connect')
        self.assertEqual((server.puts[0]['isAdmin'], server.puts[0]['name']), (True, 'KotiBot connect'))
        self.assertNotIn('password', server.puts[0])

    def test_puts_the_old_name_back_when_the_new_one_cannot_sign_in(self):
        server = Navidrome(refuse_new=True)
        with self.assertRaises(RuntimeError):
            rename.rename(NATIVE, send=server)
        self.assertEqual(server.name, OLD)

    def test_refuses_when_the_new_name_is_taken(self):
        server = Navidrome(other=['Kotibot-Connect'])
        with self.assertRaises(RuntimeError):
            rename.rename(NATIVE, send=server)
        self.assertEqual(server.puts, [])

    def test_already_renamed_changes_nothing(self):
        done = {'navidrome': {'admin_username': 'kotibot-connect', 'admin_password': 'pw'}}
        server = Navidrome()
        self.assertEqual(rename.rename(done, send=server), 'kotibot-connect')
        self.assertEqual(server.puts, [])

    def test_write_native_keeps_the_other_settings_and_the_mode(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, 'native.json')
            Path(path).write_text(json.dumps(NATIVE))
            os.chmod(path, 0o640)
            changed = json.loads(json.dumps(NATIVE))
            changed['navidrome']['admin_username'] = 'kotibot-connect'
            rename.write_native(path, changed)
            self.assertEqual(oct(os.stat(path).st_mode & 0o777), '0o640')
            self.assertEqual(json.loads(Path(path).read_text()), changed)


if __name__ == '__main__':
    unittest.main()
