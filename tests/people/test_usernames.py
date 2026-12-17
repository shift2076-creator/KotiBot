import unittest

from server_core import usernames
from subsystems.people.integrations.pocket_id import username_for


class UsernameTests(unittest.TestCase):
    def test_a_username_becomes_a_hidden_address_that_can_never_be_delivered(self):
        self.assertEqual(usernames.address('Sam.Lee_2'), 'sam.lee_2@kotibot.invalid')
        self.assertTrue(usernames.DOMAIN.endswith('.invalid'))

    def test_names_that_break_the_rule_or_are_reserved_are_refused(self):
        for bad in ('', 'ab', 'x' * 33, 'two words', 'a@b.co', '-sam', '.sam', 'sam!', 'ünï', 'admin', 'FAMILY', 'kotibot-connect'):
            with self.assertRaises(ValueError, msg=bad):
                usernames.address(bad)
            self.assertFalse(usernames.valid(bad), bad)
        for good in ('sam', 'a1b', 'sam-lee', 'x' * 32):
            self.assertTrue(usernames.valid(good), good)

    def test_signing_in_completes_a_plain_name_and_leaves_an_email_alone(self):
        self.assertEqual(usernames.complete(' Sam '), 'sam@kotibot.invalid')
        self.assertEqual(usernames.complete('Owner@Example.com'), 'owner@example.com')
        self.assertEqual(usernames.complete(''), '')
        self.assertEqual(usernames.complete('no way'), 'no way')
        self.assertEqual(usernames.complete(None), '')

    def test_pocket_id_gets_the_username_as_its_user_name(self):
        self.assertEqual(username_for(usernames.address('sam.lee')), 'sam.lee')


if __name__ == '__main__':
    unittest.main()
