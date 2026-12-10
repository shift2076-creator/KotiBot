import tempfile
import unittest
from pathlib import Path

from server_core.themes import load_dashboard_themes

CSS = '/*\n * name: {name}\n * base: {base}\n */\n:root[data-shade="{id}"] {{}}\n'


class ThemeFileTests(unittest.TestCase):
    def test_the_shipped_themes_are_listed_in_order(self):
        self.assertEqual(
            [(t['id'], t['name'], t['base']) for t in load_dashboard_themes()],
            [('black', 'Black', 'dark'), ('dark', 'Dark', 'dark'),
             ('subdued', 'Subdued', 'dark'), ('light', 'Light', 'light')],
        )

    def test_a_new_file_appears_and_a_broken_one_is_skipped(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'ocean.css').write_text(CSS.format(id='ocean', name='Ocean', base='dark'))
            (root / 'no-base.css').write_text(CSS.format(id='no-base', name='x', base='blue'))
            (root / 'copied.css').write_text(CSS.format(id='ocean', name='x', base='dark'))
            (root / 'Bad Name.css').write_text(CSS.format(id='Bad Name', name='x', base='dark'))
            with self.assertLogs('server_core.themes', 'WARNING'):
                themes = load_dashboard_themes(root)
        self.assertEqual(themes, [{'id': 'ocean', 'name': 'Ocean', 'base': 'dark'}])


if __name__ == '__main__':
    unittest.main()
