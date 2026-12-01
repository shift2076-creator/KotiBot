"""Public browser icons and the web app manifest, served without a session."""
import json
import struct
from pathlib import Path

from django.test import TestCase


def portal_folder():
    # In the image the tests sit in portal/tests; in the repository they are in tests/accounts.
    here = Path(__file__).resolve()
    return here.parents[1] if (here.parents[1] / 'templates').is_dir() else here.parents[2] / 'subsystems/accounts/portal'


STATIC = portal_folder() / 'static/portal'


class PublicIconTests(TestCase):
    def test_root_favicon_is_served_without_sign_in(self):
        response = self.client.get('/favicon.ico', secure=True)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'image/x-icon')
        self.assertEqual(response.content, (STATIC / 'favicon.ico').read_bytes())

    def test_apple_icon_is_served_without_sign_in(self):
        response = self.client.get('/apple-touch-icon.png', secure=True)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'image/png')
        self.assertEqual(response.content, (STATIC / 'apple-touch-icon.png').read_bytes())

    def test_manifest_is_served_and_points_at_the_apple_icon(self):
        response = self.client.get('/manifest.webmanifest', secure=True)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'application/manifest+json')
        manifest = json.loads(response.content)
        self.assertEqual(manifest['display'], 'standalone')
        self.assertEqual(manifest['icons'][0]['src'], '/apple-touch-icon.png')


class IconFileTests(TestCase):
    def test_favicon_holds_three_sizes(self):
        ico = (STATIC / 'favicon.ico').read_bytes()
        self.assertEqual(struct.unpack('<HHH', ico[:6]), (0, 1, 3))
        self.assertEqual([(ico[6 + 16 * i], ico[7 + 16 * i]) for i in range(3)], [(16, 16), (32, 32), (48, 48)])

    def test_apple_icon_is_180px_and_opaque(self):
        # iOS shows transparent corners as black, so the PNG colour type must be RGB (2), not RGBA.
        data = (STATIC / 'apple-touch-icon.png').read_bytes()
        self.assertEqual(data[:8], b'\x89PNG\r\n\x1a\n')
        self.assertEqual(struct.unpack('>II', data[16:24]), (180, 180))
        self.assertEqual(data[25], 2)
