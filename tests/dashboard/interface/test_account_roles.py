import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


class AccountRoleInterfaceTests(unittest.TestCase):
    def setUp(self):
        self.render = read("static/js/dashboard-render.js")
        self.actions = read("static/js/dashboard-actions.js")
        self.events = read("static/js/dashboard-events.js")
        self.api = read("static/js/dashboard-api.js")

    def test_the_system_settings_are_hidden_from_a_user(self):
        system = self.render[self.render.index('<h2 class="modal-section-title">System</h2>') - 120:]
        self.assertIn("data-dashboard-admin-only", system[:200])
        self.assertIn("[data-dashboard-admin-only]", self.actions)
        self.assertIn('status?.dashboard_user_role === "admin"', self.actions)

    def test_adding_an_account_offers_user_and_admin_with_user_first(self):
        select = self.render[self.render.index('id="dashboardUserRole"'):]
        select = select[:select.index("</select>")]
        self.assertLess(select.index('value="user"'), select.index('value="admin"'))
        self.assertIn('"/api/security/dashboard-users"', self.api)
        self.assertIn("JSON.stringify({ email, password, role })", self.api)

    def test_each_account_row_can_switch_between_admin_user_and_no_access(self):
        self.assertIn('data-dashboard-change="dashboard-user-access"', self.render)
        self.assertIn('["admin", "user", "none"]', self.render)
        self.assertIn('none: "No access"', self.render)
        self.assertIn('"/api/security/dashboard-users/access"', self.api)
        self.assertIn('"dashboard-user-access"', self.events)

    def test_the_account_list_is_only_requested_for_an_admin(self):
        self.assertIn("isAdmin ? renderDashboardUsers?.()", self.actions)

    def test_portal_accounts_can_be_imported_by_an_admin(self):
        self.assertIn('id="dashboardPortalImport"', self.render)
        self.assertIn('data-dashboard-action="import-portal-accounts"', self.render)
        card = self.render[self.render.index("Import Portal Accounts") - 200:]
        self.assertIn("data-dashboard-admin-only", card[:260])
        self.assertIn('"/api/security/dashboard-users/import"', self.api)
        self.assertIn('"import-portal-accounts"', self.events)
        self.assertIn("export_accounts", self.render)


if __name__ == "__main__":
    unittest.main()
