import importlib.util
import json
import os
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / 'deploy'
spec = importlib.util.spec_from_file_location('set_calibre_account', ROOT / 'stack/kotibot/set_calibre_account.py')
set_calibre_account = importlib.util.module_from_spec(spec)
spec.loader.exec_module(set_calibre_account)


class SetCalibreAccountTests(unittest.TestCase):
    def test_merge_adds_replaces_and_removes_one_person(self):
        text = set_calibre_account.merge('', 'a@example.test', 'ann', 'one')
        text = set_calibre_account.merge(text, 'b@example.test', 'bo', 'two')
        text = set_calibre_account.merge(text, 'a@example.test', 'ann', 'three')
        self.assertEqual(json.loads(text)['a@example.test']['password'], 'three')
        text = set_calibre_account.merge(text, 'a@example.test', '', '')
        self.assertEqual(list(json.loads(text)), ['b@example.test'])

    def test_merge_refuses_a_file_that_is_not_an_object(self):
        with self.assertRaises(ValueError):
            set_calibre_account.merge('[]', 'a@example.test', 'ann', 'one')

    def test_write_replaces_the_file_and_leaves_no_temporary(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, 'calibre-accounts')
            set_calibre_account.write(path, 'old', owner=None)
            set_calibre_account.write(path, 'new', owner=None)
            self.assertEqual(Path(path).read_text(), 'new')
            self.assertEqual(os.listdir(folder), ['calibre-accounts'])
            if os.name == 'posix':
                self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)


if __name__ == '__main__':
    unittest.main()
