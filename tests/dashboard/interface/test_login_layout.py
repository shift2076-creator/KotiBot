import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


class LoginLayoutTests(unittest.TestCase):
    def test_phone_fields_use_the_full_width(self):
        template = (ROOT / 'templates/login.html').read_text(encoding='utf-8')
        css = (ROOT / 'static/css/style.css').read_text(encoding='utf-8')
        self.assertIn('class="dashboard-home-card login-form"', template)
        phone = css.split('/* Sign-in on a phone', 1)[1].split('\n}\n', 1)[0]
        self.assertIn('@media (max-width: 42rem)', phone)
        self.assertIn('.login-form .client-menu-inline-field { grid-template-columns: minmax(0, 1fr); }', phone)


if __name__ == '__main__':
    unittest.main()
