import shutil
import subprocess
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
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


@unittest.skipUnless(shutil.which('bash') and shutil.which('curl'), 'needs bash and curl')
class JellyfinScanTests(unittest.TestCase):
    """Runs the script's own scan_jellyfin against a local stand-in for Jellyfin."""

    def run_scan(self, key, status=204, serve=True):
        seen = []

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                seen.append((self.path, self.headers.get('Authorization')))
                self.send_response(status)
                self.end_headers()

            def log_message(self, *args):
                pass

        server = HTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            with tempfile.TemporaryDirectory() as root:
                keyfile = Path(root) / 'jellyfin-api-key'
                if key is not None:
                    keyfile.write_text(key, encoding='utf-8')
                url = 'http://127.0.0.1:%d' % (server.server_port if serve else 1)
                text = SCRIPT.read_text(encoding='utf-8')
                start = text.index('scan_jellyfin() {')
                body = text[start:text.index('\nrun_round() {')]
                script = ('log() { echo "$*"; }\nJELLYFIN_URL=' + url + '\nJELLYFIN_KEY_FILE=' + str(keyfile)
                          + '\n' + body + '\nscan_jellyfin; echo "rc=$?"')
                result = subprocess.run(['bash', '-c', script], capture_output=True, text=True, timeout=60)
        finally:
            server.shutdown()
        return result.stdout, seen

    def test_posts_a_library_refresh_with_the_key_and_logs_no_key(self):
        out, seen = self.run_scan('abc123')
        self.assertEqual(seen, [('/Library/Refresh', 'MediaBrowser Token="abc123"')])
        self.assertIn('Asked Jellyfin to scan', out)
        self.assertNotIn('abc123', out)
        self.assertIn('rc=0', out)

    def test_no_key_file_is_skipped_quietly(self):
        out, seen = self.run_scan(None)
        self.assertEqual(seen, [])
        self.assertIn('skipped', out)
        self.assertIn('rc=0', out)

    def test_a_failed_request_never_fails_the_round(self):
        out, _ = self.run_scan('abc123', status=401)
        self.assertIn('request failed', out)
        self.assertIn('rc=0', out)

    def test_unreachable_jellyfin_never_fails_the_round(self):
        out, _ = self.run_scan('abc123', serve=False)
        self.assertIn('request failed', out)
        self.assertIn('rc=0', out)

    def test_round_scans_only_when_films_arrived(self):
        text = SCRIPT.read_text(encoding='utf-8')
        self.assertIn('(( new > 0 )) && scan_jellyfin', text)
        self.assertLess(text.index('(( new > 0 )) && scan_jellyfin'), text.index('log "Round result:'))


if __name__ == '__main__':
    unittest.main()
