from unittest.mock import patch

from django.test import TestCase

from portal.models import User
from portal.services import ADAPTERS


class _VaultStub:
    modes = ('isolated',)
    requires_browser_bundle = True


class AddUserWizardTests(TestCase):
    """The admin Add user page is a five-step wizard: Person, Access (creates the invitation), Shared logins, Invite, Phone. These tests pin the markup it depends on."""

    def setUp(self):
        self.admin = User.objects.create_user(username='admin-id', email='admin@example.com',
            password='Existing-good-password-928!', display_name='Owner', role='admin')
        self.client.force_login(self.admin)

    def test_admin_page_has_the_step_bar_and_panes_for_every_step(self):
        markup = self.client.get('/users/add', secure=True).content.decode()
        self.assertIn('class="wizard-steps"', markup)
        self.assertIn('class="wizard-nav"', markup)
        for step in ('1', '2', '3', '4', '5'):
            self.assertIn(f'data-wizard-step="{step}"', markup)
        self.assertNotIn('data-wizard-step="6"', markup)
        self.assertNotIn('Create accounts', markup)
        for pane in ('1', '2'):
            self.assertIn(f'data-pane="{pane}"', markup)
        # The Create invitation button belongs to step 2 (Access). The access choices are already on that page, so there is no review.
        self.assertIn('<button class="submit" type="submit" data-pane="2"', markup)
        self.assertNotIn('class="review"', markup)

    def test_invitation_page_has_the_invite_and_phone_panes(self):
        response = self.client.post('/users/add', {'name': 'Sam Rivera', 'role': 'user'}, secure=True)
        self.assertEqual(response.status_code, 200)
        markup = response.content.decode()
        self.assertIn('data-pane="5"', markup)
        self.assertIn('class="invitation"', markup)
        # The code and QR show on the Shared logins step (3) as well as the Invite step (4), so the admin can see the code they attach to.
        self.assertIn('class="invite-details" data-pane="3 4"', markup)
        # The Invitation heading belongs to the steps that show the invitation; it must never appear empty on Access.
        self.assertIn('<h2 data-pane="3 4 5">Invitation</h2>', markup)

    def test_phone_step_matches_the_current_setup(self):
        markup = self.client.post('/users/add', {'name': 'Sam Rivera', 'role': 'user'}, secure=True).content.decode()
        self.assertIn('Pair a phone', markup)
        self.assertIn('Settings, Accounts, with the same email', markup)
        # The USB helper run from the admin's computer is no longer how apps reach a phone.
        self.assertNotIn('sync helper', markup)
        self.assertNotIn('unrelenting', markup)

    def test_shared_login_step_uses_the_lowercase_admin_email(self):
        # The vault key is derived from the email; Vaultwarden expects it lowercased, so a capital letter
        # would make a correct master password fail.
        self.admin.email = 'Owner@Example.com'
        self.admin.save(update_fields=['email'])
        with patch.dict(ADAPTERS, {'passwords': _VaultStub()}):
            response = self.client.post('/users/add', {'name': 'Sam Rivera', 'role': 'user',
                'service_books': 'shared', 'service_passwords': 'isolated'}, secure=True)
        markup = response.content.decode()
        self.assertIn('data-email="owner@example.com"', markup)
        self.assertNotIn('Owner@Example.com', markup)

    def test_admin_page_loads_the_wizard_script(self):
        markup = self.client.get('/users/add', secure=True).content.decode()
        self.assertIn('src="/users/add-wizard.js"', markup)

    def test_wizard_script_is_served_as_javascript(self):
        response = self.client.get('/users/add-wizard.js', secure=True)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'application/javascript; charset=utf-8')
        self.assertIn(b"document.body.dataset.mode !== 'admin'", response.content)

    def test_sign_in_page_does_not_load_the_wizard(self):
        self.client.logout()
        markup = self.client.get('/users/sign-in', secure=True).content.decode()
        self.assertNotIn('add-wizard.js', markup)
        self.assertNotIn('class="wizard-steps"', markup)


class AddUserPrefillTests(TestCase):
    """KotiBot's Accounts window links to Add user with the person's name, role and service choices."""

    def setUp(self):
        self.admin = User.objects.create_user(username='admin-id', email='admin@example.com',
            password='Existing-good-password-928!', display_name='Owner', role='admin')
        self.client.force_login(self.admin)

    def checked(self, markup, key):
        import re
        found = re.search(rf'name="service_{key}" value="(\w+)"[^>]*aria-label="[^"]*"[^>]* checked', markup)
        return found.group(1) if found else None

    def test_name_and_role_arrive_filled_in(self):
        markup = self.client.get('/users/add?name=Sam%20Rivera&role=admin', secure=True).content.decode()
        self.assertIn('value="Sam Rivera"', markup)
        self.assertRegex(markup, r'name="role" value="admin" checked')

    def test_a_service_choice_is_used_only_when_that_service_offers_it(self):
        with patch.dict(ADAPTERS, {}, clear=False):
            markup = self.client.get('/users/add?service_books=none&service_games=isolated', secure=True).content.decode()
        self.assertEqual(self.checked(markup, 'books'), 'none')
        # Games has no per-user choice, so the page keeps its default (Shared).
        self.assertEqual(self.checked(markup, 'games'), 'shared')

    def test_a_long_or_markup_name_is_cut_and_escaped(self):
        markup = self.client.get('/users/add?name=' + '<b>' + 'x' * 200, secure=True).content.decode()
        self.assertNotIn('<b>x', markup)
        self.assertNotIn('x' * 81, markup)

    def test_the_prefill_is_ignored_on_other_pages(self):
        self.client.logout()
        markup = self.client.get('/users/sign-in?name=Sam&role=admin', secure=True).content.decode()
        self.assertNotIn('value="Sam"', markup)

    def test_nothing_is_created_by_opening_the_link(self):
        before = User.objects.count()
        self.client.get('/users/add?name=Sam&role=admin&service_books=none', secure=True)
        self.assertEqual(User.objects.count(), before)
