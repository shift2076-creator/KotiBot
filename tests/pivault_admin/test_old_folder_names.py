from pathlib import Path
import tempfile
import unittest

from subsystems.pivault_admin.store import adopt_old_folder


class OldFolderNameTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.data = Path(temp.name)

    def test_the_old_folder_is_renamed_once_and_stays_reachable_under_the_old_name(self):
        old = self.data / "pivault-admin"
        old.mkdir()
        (old / "admin.sqlite3").write_text("rows")
        new = adopt_old_folder(self.data / "kotibot-admin")
        self.assertFalse(new.is_symlink())
        self.assertEqual((new / "admin.sqlite3").read_text(), "rows")
        self.assertTrue(old.is_symlink())
        self.assertEqual((old / "admin.sqlite3").read_text(), "rows")
        self.assertEqual(adopt_old_folder(new), new)

    def test_an_existing_new_folder_or_a_fresh_install_is_left_alone(self):
        adopt_old_folder(self.data / "kotibot-clients")
        self.assertEqual(list(self.data.iterdir()), [])
        (self.data / "pivault-clients").mkdir()
        (self.data / "kotibot-clients").mkdir()
        adopt_old_folder(self.data / "kotibot-clients")
        self.assertFalse((self.data / "pivault-clients").is_symlink())
