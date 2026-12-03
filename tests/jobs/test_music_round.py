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
    printf 'one\ta\tt\t-\ti\ttrack\tr\twhy\n'
    printf 'two\ta\tt\t-\ti\ttrack\tr\twhy\n'
}
transfer() { [[ "$1" == "$THROTTLE_KEY" ]] && return 4; [[ "$1" != "$FAIL_KEY" ]]; }
for key in $DONE_KEYS; do mkdir -p "$BASE/state"; : > "$BASE/state/$key.done"; done
run_round test
'''


@unittest.skipUnless(shutil.which('bash') and shutil.which('flock'), 'needs bash and flock')
class MusicRoundSummaryTests(unittest.TestCase):
    def run_round(self, fail_key='', done_keys='', limit='25', throttle_key=''):
        with tempfile.TemporaryDirectory() as folder:
            return subprocess.run(
                ['bash', '-c', HARNESS, 'harness', str(SCRIPT), folder],
                env={'PATH': '/usr/bin:/bin', 'FAIL_KEY': fail_key, 'DONE_KEYS': done_keys, 'NIGHTLY_LIMIT': limit, 'THROTTLE_KEY': throttle_key},
                capture_output=True, text=True, timeout=30)

    def test_a_failed_download_is_reported_and_the_rest_still_download(self):
        result = self.run_round(fail_key='one')
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertNotIn('Queue complete', result.stdout)
        self.assertIn('Round result: 1 new; 1 incomplete.', result.stdout)

    def test_every_pending_recording_is_downloaded_in_one_round(self):
        result = self.run_round()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('Round result: 2 new; 0 incomplete.', result.stdout)

    def test_a_round_stops_at_the_nightly_limit(self):
        result = self.run_round(limit='1')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('Nightly limit of 1 reached', result.stdout)
        self.assertIn('Round result: 1 new; 0 incomplete.', result.stdout)

    def test_throttling_stops_the_round_without_counting_a_failure(self):
        result = self.run_round(throttle_key='one')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('archive.org is throttling', result.stdout)
        self.assertIn('Round result: 0 new; 0 incomplete.', result.stdout)

    def test_throttling_after_some_downloads_keeps_them(self):
        result = self.run_round(throttle_key='two')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('Round result: 1 new; 0 incomplete.', result.stdout)

    def test_a_finished_queue_is_reported_complete(self):
        result = self.run_round(done_keys='one two')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('Queue complete: nothing left to download.', result.stdout)
        self.assertIn('Round result: 0 new; 0 incomplete.', result.stdout)


@unittest.skipUnless(shutil.which('bash'), 'needs bash')
class MusicQueueTests(unittest.TestCase):
    def test_every_queue_line_is_complete_unique_and_dated_within_its_rights_basis(self):
        result = subprocess.run(['bash', '-c', 'source "$1"; queue', 'harness', str(SCRIPT)],
                                capture_output=True, text=True, timeout=30, check=True)
        rows = [line.split('\t') for line in result.stdout.splitlines()]
        for row in rows:
            self.assertEqual(len(row), 8, row)
            key, artist, title, year, archive_id, pick, rights, _ = row
            self.assertRegex(key, r'^[a-z0-9-]+$')
            self.assertRegex(archive_id, r'^[A-Za-z0-9._-]+$')
            self.assertIn(pick, ('track', 'album'), key)
            self.assertNotIn('/', artist + title, key)
            if 'before 1926' in rights:
                self.assertLess(int(year), 1926, key)
        for column in (0, 4):
            values = [row[column] for row in rows]
            self.assertEqual(len(values), len(set(values)))


if __name__ == '__main__':
    unittest.main()
