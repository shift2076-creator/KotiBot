import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


class ServicesSharedNameTests(unittest.TestCase):
    def setUp(self):
        self.source = (ROOT / "static/js/dashboard-services.js").read_text(encoding="utf-8")

    def test_the_shared_sign_in_user_name_starts_as_family(self):
        self.assertIn('const SHARED_NAME = "family";', self.source)

    def test_only_the_shared_fields_use_it_and_a_saved_name_wins(self):
        self.assertIn('app.username || (prefix === "shared" ? SHARED_NAME : "")', self.source)
        self.assertEqual(self.source.count("SHARED_NAME"), 2)


if __name__ == "__main__":
    unittest.main()
