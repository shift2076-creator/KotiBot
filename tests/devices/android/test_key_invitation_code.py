import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
KEY = ROOT / "android/key/app/src/main"


def read(path):
    return (KEY / path).read_text(encoding="utf-8")


class KeyInvitationCodeTests(unittest.TestCase):
    def test_key_keeps_the_code_from_an_invitation_link_and_sends_it_once(self):
        main = read("java/com/kotibot/keyclient/MainActivity.kt")
        self.assertIn('startsWith("c=")', main)
        self.assertIn("code.length != 6", main)
        self.assertIn('putString("inviteCode", code)', main)
        handshake = read("java/com/kotibot/keyclient/HandshakeService.kt")
        self.assertIn('put("inviteCode", inviteCode)', handshake)
        self.assertLess(handshake.index('"handshake", data'), handshake.index('remove("inviteCode")'))

    def test_key_opens_the_join_link_the_invitation_qr_carries(self):
        manifest = read("AndroidManifest.xml")
        self.assertIn('android:host="192.168.4.90"', manifest)
        self.assertIn('android:path="/join"', manifest)

    def test_the_server_reads_the_same_field_the_app_sends(self):
        self.assertIn("data.get('inviteCode')", (ROOT / "kotibot_server.py").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
