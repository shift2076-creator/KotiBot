import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from flask import Flask

from subsystems.security.kotibot_security import KotiBotSecurity, SecurityConfig

ROOT = Path(__file__).resolve().parents[3]


class InvitePhoneTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.security = KotiBotSecurity(SecurityConfig(
            base_dir=Path(temp.name), allowed_origins=(("https", "kotibot.lan", 443),)))
        app = Flask(__name__)
        self.security.init_app(app)
        self.context = app.test_request_context('/handshake', base_url='https://kotibot.lan')
        self.context.push()
        self.addCleanup(self.context.pop)

    def test_a_code_approves_one_phone_once(self):
        self.security.remember_invite_phone('ABC DEF', 'Nova@Example.com')
        self.assertEqual(self.security.claim_invite_phone('abcdef'), 'nova@example.com')
        self.assertIsNone(self.security.claim_invite_phone('ABCDEF'))

    def test_wrong_short_and_cancelled_codes_approve_nothing(self):
        self.security.remember_invite_phone('ABCDEF', 'nova@example.com')
        for code in ('ABCDEG', 'ABC', '', None):
            self.assertIsNone(self.security.claim_invite_phone(code))
        self.security.forget_invite_phone('ABC DEF')
        self.assertIsNone(self.security.claim_invite_phone('ABCDEF'))

    def test_codes_are_stored_hashed_and_expire(self):
        self.security.remember_invite_phone('ABCDEF', 'nova@example.com')
        stored = str(self.security.state['invite_phones'])
        self.assertNotIn('ABCDEF', stored)
        for entry in self.security.state['invite_phones'].values():
            entry['at'] -= 7201
        self.assertIsNone(self.security.claim_invite_phone('ABCDEF'))

    def test_guessing_is_limited_per_address(self):
        self.security.remember_invite_phone('ABCDEF', 'nova@example.com')
        for guess in range(10):
            self.assertIsNone(self.security.claim_invite_phone('AAAAA%d' % guess))
        self.assertIsNone(self.security.claim_invite_phone('ABCDEF'))

    def test_handshake_approves_with_an_invitation_code_and_keeps_the_token_step(self):
        source = (ROOT / 'kotibot_server.py').read_text(encoding='utf-8')
        block = source[source.index('def handshake():'):source.index("def provision():")]
        self.assertIn("claim_invite_phone(data.get('inviteCode'))", block)
        self.assertIn("c['provisioned'] = True", block)
        self.assertIn('**enrollment', block)
        self.assertIn("'provisioned': False", block)


if __name__ == '__main__':
    unittest.main()
