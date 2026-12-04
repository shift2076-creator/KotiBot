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
        body = self.render[self.render.index("function dashboardSettingsBodyHtml"):]
        body = body[:body.index("function dashboardSyncHelperHtml")]
        for group in ("Devices", "Server"):
            part = body[body.index(f'dashboardSettingsGroupHtml("{group}"'):]
            self.assertIn("], { admin: true })}", part[:part.index("], {") + 20])
        for label in ("Accounts", "Android Devices", "Android Sync", "Certificate"):
            line = next(l for l in body.splitlines() if f'label: "{label}"' in l)
            self.assertIn("admin: true", line, label)
        # Hidden until the sign-in is known to be an Admin.
        self.assertIn('data-dashboard-admin-only hidden', self.render)
        self.assertIn("[data-dashboard-admin-only]", self.actions)
        self.assertIn('status?.dashboard_user_role === "admin"', self.actions)

    def test_adding_an_account_offers_user_and_admin_with_user_first(self):
        select = self.render[self.render.index('id="dashboardUserRole"'):]
        select = select[:select.index("</select>")]
        self.assertLess(select.index('value="user"'), select.index('value="admin"'))
        self.assertIn('"/api/security/dashboard-users"', self.api)
        self.assertIn("JSON.stringify({ email, password, role, service_access })", self.api)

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

    def test_add_user_and_each_account_offer_the_portals_service_choices(self):
        for label in ("Books", "Music", "Documents", "Password Manager", "Photos", "Offline Wiki"):
            self.assertIn(f'"{label}"', self.render)
        # Individual only where an integration can create per-person accounts.
        self.assertIn('["documents", "Documents", ["isolated", "none"]]', self.render)
        self.assertIn('["passwords", "Password Manager", ["isolated"]]', self.render)
        self.assertIn('["radicale", "Calendar and Contacts", ["shared", "isolated", "none"]]', self.render)
        self.assertIn('["photos", "Photos", ["shared", "isolated", "none"]]', self.render)
        self.assertIn('id="dashboardUserServices"', self.render)
        self.assertIn('dashboardServiceAccessFrom(document.getElementById("dashboardUserServices"))', self.actions)
        self.assertIn('"/api/security/dashboard-users/services"', self.api)
        for action in ("toggle-dashboard-user-services", "dashboard-user-service"):
            self.assertIn(f'"{action}"', self.events)

    def test_the_ui_choices_match_the_servers_rules(self):
        import re
        from subsystems.security.portal_accounts import MODES, default_mode
        found = dict(
            (key, tuple(re.findall(r'"(\w+)"', modes)))
            for key, _, modes in re.findall(r'\["(\w+)", "([^"]+)", (\[[^\]]+\])\]', self.render)
        )
        self.assertEqual(found, {k: tuple(v) for k, v in MODES.items()})
        defaults = re.search(r"DASHBOARD_SERVICE_DEFAULTS = \{([^}]+)\}", self.render).group(1)
        self.assertEqual(dict(re.findall(r'(\w+): "(\w+)"', defaults)),
                         {k: default_mode(k) for k in MODES if default_mode(k) != "none"})

    def test_each_account_links_to_the_portal_add_user_page_with_its_choices(self):
        self.assertIn("window.dashboardPortalAddUserUrl", self.render)
        self.assertIn("/users/add?", self.render)
        self.assertIn("service_${key}", self.render)
        link = self.render[self.render.index("Create service accounts") - 330:]
        self.assertIn('rel="noopener noreferrer"', link[:330])
        self.assertIn("escAttr(window.dashboardPortalAddUserUrl(user))", link[:330])


if __name__ == "__main__":
    unittest.main()
