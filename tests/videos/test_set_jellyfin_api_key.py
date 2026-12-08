import importlib.util
import os
import tempfile
import unittest
from pathlib import Path

SPEC = importlib.util.spec_from_file_location(
    'set_jellyfin_api_key', Path(__file__).resolve().parents[2] / 'deploy/stack/kotibot/set_jellyfin_api_key.py')
setter = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(setter)


class SetterTests(unittest.TestCase):
    def test_key_shape(self):
        self.assertTrue(setter.valid('0123456789abcdef' * 2))
        for bad in ('', 'short', 'a' * 20 + '"', 'a b' * 10):
            self.assertFalse(setter.valid(bad), bad)

    def test_written_private(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, 'jellyfin-api-key')
            setter.write(path, 'k\n', owner=None)
            self.assertEqual(Path(path).read_text(), 'k\n')
            self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
            self.assertEqual(os.listdir(folder), ['jellyfin-api-key'])


if __name__ == '__main__':
    unittest.main()
