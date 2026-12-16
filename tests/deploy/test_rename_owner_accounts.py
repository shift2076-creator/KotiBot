import importlib.util
import json
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    'rename_owner_accounts', Path(__file__).resolve().parents[2] / 'deploy/stack/kotibot/rename_owner_accounts.py')
rename = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rename)


def database(folder, table, column, names):
    path = os.path.join(folder, table + '.db')
    con = sqlite3.connect(path)
    con.execute(f'create table "{table}" (id integer primary key, "{column}" text, email text)')
    con.executemany(f'insert into "{table}" ("{column}", email) values (?, ?)', names)
    con.commit()
    con.close()
    return path


def read(path, table, column):
    con = sqlite3.connect(path)
    try:
        return con.execute(f'select "{column}", email from "{table}" order by id').fetchall()
    finally:
        con.close()


class ChangeTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)

    def test_dry_run_changes_nothing_and_apply_renames_one_row_and_sets_the_email(self):
        path = database(self.folder.name, 'user', 'user_name', [('serialnumberx@proton.me', 'a@x'), ('family', 'f@x')])
        args = (path, 'user', 'user_name', 'serialnumberx@proton.me', 'admin', {'email': rename.EMAIL})
        self.assertEqual(rename.change(*args, apply=False), 'ready')
        self.assertEqual(read(path, 'user', 'user_name')[0], ('serialnumberx@proton.me', 'a@x'))
        self.assertEqual(rename.change(*args, apply=True), 'ready')
        self.assertEqual(read(path, 'user', 'user_name'), [('admin', rename.EMAIL), ('family', 'f@x')])
        self.assertEqual(rename.change(*args, apply=False), 'done')

    def test_refuses_a_missing_ambiguous_or_taken_name(self):
        path = database(self.folder.name, 'users', 'username', [('shift2076', ''), ('Admin', ''), ('x', ''), ('x', '')])
        self.assertEqual(rename.change(path, 'users', 'username', 'nobody', 'zzz', {}, apply=True), 'missing')
        self.assertEqual(rename.change(path, 'users', 'username', 'x', 'y', {}, apply=True), 'ambiguous')
        self.assertEqual(rename.change(path, 'users', 'username', 'shift2076', 'admin', {}, apply=True), 'taken')
        self.assertEqual([r[0] for r in read(path, 'users', 'username')], ['shift2076', 'Admin', 'x', 'x'])

    def test_a_same_name_row_only_gets_its_email_changed(self):
        path = database(self.folder.name, 'user', 'name', [('kotibot-connect', 'search@pivault.invalid'), ('family', 'f')])
        args = (path, 'user', 'name', 'kotibot-connect', 'kotibot-connect', {'email': rename.CONNECT_EMAIL})
        self.assertEqual(rename.change(*args, apply=True), 'ready')
        self.assertEqual(read(path, 'user', 'name'), [('kotibot-connect', rename.CONNECT_EMAIL), ('family', 'f')])
        self.assertEqual(rename.change(*args, apply=True), 'done')

    def test_own_sign_in_names_follow_and_nothing_else_does(self):
        text = json.dumps({'jukebox-accounts': {'o@x': {'username': 'serialnumberx@proton.me', 'password': 'p'}},
                           'arcade-accounts': {'o@x': {'username': 'shift2076', 'password': 'q'}},
                           'shared': {'jukebox-accounts': {'username': 'family', 'password': 'r'}}})
        text, count = rename.rename_own(text, 'serialnumberx@proton.me', 'admin', 'jukebox-accounts')
        data = json.loads(text)
        self.assertEqual(count, 1)
        self.assertEqual(data['jukebox-accounts']['o@x'], {'username': 'admin', 'password': 'p'})
        self.assertEqual(data['arcade-accounts']['o@x']['username'], 'shift2076')
        self.assertEqual(data['shared']['jukebox-accounts']['username'], 'family')

    def test_the_plan_names_the_owner_accounts_and_never_the_shared_ones(self):
        olds = {row[0]: row[5] for row in rename.SQLITE}
        self.assertEqual(olds, {'Jukebox': 'serialnumberx@proton.me', 'Library': 'kotibot-connect', 'Arcade': 'shift2076'})
        self.assertNotIn('family', [row[5] for row in rename.SQLITE])


if __name__ == '__main__':
    unittest.main()
