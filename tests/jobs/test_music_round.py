import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / 'subsystems/jobs/music/PiVault-Music.sh'

# Source the script, then replace the host check, the queue and the download: no network, no media drive.
HARNESS = r'''
source "$1"
BASE=$2/job
MUSIC_ROOT=$2/music
host_check() { return 0; }
queue() {
    printf 'classical\tone\ta\tt\t-\ti\ttrack\tr\twhy\n'
    printf 'holiday\ttwo\ta\tt\t-\ti\ttrack\tr\twhy\n'
}
transfer() { [[ "$2" != "$FAIL_KEY" ]]; }
for key in $DONE_KEYS; do mkdir -p "$BASE/state"; : > "$BASE/state/$key.done"; done
run_round test
'''


@unittest.skipUnless(shutil.which('bash') and shutil.which('flock'), 'needs bash and flock')
class MusicRoundSummaryTests(unittest.TestCase):
    def run_round(self, fail_key='', done_keys=''):
        with tempfile.TemporaryDirectory() as folder:
            return subprocess.run(
                ['bash', '-c', HARNESS, 'harness', str(SCRIPT), folder],
                env={'PATH': '/usr/bin:/bin', 'FAIL_KEY': fail_key, 'DONE_KEYS': done_keys},
                capture_output=True, text=True, timeout=30)

    def test_a_failed_download_does_not_mark_its_genre_complete(self):
        result = self.run_round(fail_key='one')
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertNotIn('queue complete', result.stdout)
        self.assertIn('1 new; 0 genres already satisfied today; 0 exhausted; 1 incomplete.', result.stdout)

    def test_a_genre_with_nothing_left_is_reported_complete(self):
        result = self.run_round(done_keys='one')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('classical: queue complete.', result.stdout)
        self.assertNotIn('holiday: queue complete.', result.stdout)
        self.assertIn('1 new; 0 genres already satisfied today; 1 exhausted; 0 incomplete.', result.stdout)


if __name__ == '__main__':
    unittest.main()
