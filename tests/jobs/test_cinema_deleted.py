import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / 'subsystems/jobs/cinema/PiVault-Cinema.sh'


@unittest.skipUnless(shutil.which('bash') and shutil.which('grep'), 'needs bash and grep')
class DeletedFilmTests(unittest.TestCase):
    """Runs the script's own skip test against a list like the one the Videos page writes."""

    def skipped(self, title, year, listed):
        text = SCRIPT.read_text(encoding='utf-8')
        line = next(l.strip() for l in text.splitlines() if 'deleted-videos.txt' in l)
        self.assertLess(text.index(line), text.index('transfer "$key" "$title" "$year" "$LOC_URL"'))
        with tempfile.TemporaryDirectory() as root:
            if listed is not None:
                folder = Path(root) / 'decisions'
                folder.mkdir()
                (folder / 'deleted-videos.txt').write_text(listed, encoding='utf-8')
            script = line + ' exit 0; fi; exit 1'
            result = subprocess.run(['bash', '-c', script], env={
                'PATH': '/usr/bin:/bin', 'NOTIFICATION_ROOT': root, 'title': title, 'year': year})
            return result.returncode == 0

    def test_only_an_exact_title_and_year_is_skipped(self):
        listed = 'Freaks (1932)\nM (1931)\n'
        self.assertTrue(self.skipped('Freaks', '1932', listed))
        self.assertFalse(self.skipped('Freaks', '1933', listed))
        self.assertFalse(self.skipped('Freak', '1932', listed))

    def test_no_list_skips_nothing(self):
        self.assertFalse(self.skipped('Freaks', '1932', None))


if __name__ == '__main__':
    unittest.main()
