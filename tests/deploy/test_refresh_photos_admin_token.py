import importlib.util
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

spec = importlib.util.spec_from_file_location(
    'refresh', Path(__file__).resolve().parents[2] / 'deploy/stack/kotibot/refresh_photos_admin_token.py')
refresh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(refresh)


class RefreshTests(unittest.TestCase):
    def test_swaps_the_old_token_everywhere_and_the_own_entry_only(self):
        data = {'photos-accounts': {'o@x': {'token': 'stale'}, 'w@x': {'token': 'hers'}},
                'shared': {'photos-accounts': {'token': 'old'}}}
        out, count = refresh.replace_tokens(data, 'old', 'NEW', 'o@x')
        self.assertEqual(count, 2)
        self.assertEqual(out['photos-accounts'], {'o@x': {'token': 'NEW'}, 'w@x': {'token': 'hers'}})
        self.assertEqual(out['shared']['photos-accounts'], {'token': 'NEW'})

    def test_an_unknown_old_token_never_matches_blank_entries(self):
        data = {'photos-accounts': {'o@x': {'token': ''}, 'w@x': {'token': ''}}}
        out, count = refresh.replace_tokens(data, '', 'NEW', 'o@x')
        self.assertEqual((count, out['photos-accounts']['w@x']['token']), (1, ''))

    def test_own_email_needs_to_be_clear(self):
        one = {'photos-accounts': {'o@x': {'token': 't'}}}
        two = {'photos-accounts': {'o@x': {'token': 't'}, 'w@x': {'token': 'u'}}}
        self.assertEqual(refresh.own_email(one), 'o@x')
        self.assertEqual(refresh.own_email(two, 'w@x'), 'w@x')
        with self.assertRaises(ValueError):
            refresh.own_email(two)
        with self.assertRaises(ValueError):
            refresh.own_email(one, 'zz@x')

    def test_main_writes_both_files_and_prints_no_secret(self):
        with tempfile.TemporaryDirectory() as folder:
            native, sign_ins = os.path.join(folder, 'native.json'), os.path.join(folder, 'accounts.json')
            Path(native).write_text(json.dumps({'lychee': {'admin_token': 'old'}}))
            Path(sign_ins).write_text(json.dumps({'photos-accounts': {'o@x': {'token': 'old'}}}))
            with mock.patch.object(refresh, 'NATIVE', native), mock.patch.object(refresh, 'SIGN_INS', sign_ins), \
                    mock.patch.object(refresh, 'OWNER', None), mock.patch('getpass.getpass', return_value='pw'), \
                    mock.patch('builtins.print') as shown:
                refresh.main([], token_for=lambda base, user, password: 'BRAND-NEW')
            self.assertEqual(json.loads(Path(native).read_text())['lychee']['admin_token'], 'BRAND-NEW')
            self.assertEqual(json.loads(Path(sign_ins).read_text())['photos-accounts']['o@x']['token'], 'BRAND-NEW')
            self.assertNotIn('BRAND-NEW', ' '.join(str(c) for c in shown.call_args_list))


if __name__ == '__main__':
    unittest.main()
