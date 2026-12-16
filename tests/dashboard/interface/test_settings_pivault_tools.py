import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]


class SettingsPivaultToolsTests(unittest.TestCase):
    def setUp(self):
        self.render = (ROOT / "static/js/dashboard-render.js").read_text(encoding="utf-8")
        start = self.render.index("const DASHBOARD_PIVAULT_TOOLS = [")
        self.tools = self.render[start:self.render.index("];", start)]

    def test_the_tools_are_listed_with_their_targets(self):
        expected = {
            "Passwords": 'service: "passwords"',
            "SSO": 'service: "signin"',
        }
        found = re.findall(r'label: "([^"]+)"', self.tools)
        self.assertEqual(sorted(found), sorted(expected))
        for label, target in expected.items():
            line = next(l for l in self.tools.splitlines() if f'"{label}"' in l)
            self.assertIn(target, line, label)

    def test_sso_is_the_last_tile_of_the_admin_system_group(self):
        body = self.settings_body()
        system = body[body.index('dashboardSettingsGroupHtml("System"'):]
        self.assertIn('dashboardPivaultToolTileHtml("SSO")\n    ], { admin: true })', system)

    def test_kotibot_has_no_entry_of_its_own(self):
        self.assertNotIn('label: "KotiBot"', self.tools)

    def test_links_come_from_the_shared_resolver_and_open_safely(self):
        self.assertIn("window.dashboardServiceUrl(tool.service)", self.render)
        item = self.render[self.render.index("function dashboardPivaultToolTileHtml"):]
        item = item[:item.index("function dashboardSettingsGroupHtml")]
        self.assertIn('target="_blank" rel="noopener noreferrer"', item)

    def settings_body(self):
        body = self.render[self.render.index("function dashboardSettingsBodyHtml"):]
        return body[:body.index("const DASHBOARD_CERTIFICATE_STEPS")]

    def test_settings_is_named_settings_in_the_window_and_the_navigation(self):
        self.assertIn('<h1 id="settingsModalTitle" class="modal-title">Settings</h1>', self.render)
        self.assertIn('<span class="aside-label">Settings</span>', self.render)
        self.assertNotIn("KotiBot System", self.render)

    def test_groups_and_their_icons_are_alphabetical(self):
        body = self.settings_body()
        names = re.findall(r'dashboardSettingsGroupHtml\("([^"]+)"|class="modal-section-title">([^<]+)<', body)
        names = [a or b for a, b in names]
        self.assertEqual(names, sorted(names, key=str.lower))
        for group in body.split("dashboardSettingsGroupHtml(")[1:]:
            group = group[:group.index("])}") if "])}" in group else group.index("], {")]
            labels = [a or b for a, b in re.findall(r'label: "([^"]+)"|ToolTileHtml\("([^"]+)"\)', group)]
            self.assertEqual(labels, sorted(labels, key=str.lower))

    def test_content_is_one_group_and_the_account_group_is_people(self):
        names = re.findall(r'dashboardSettingsGroupHtml\("([^"]+)"', self.settings_body())
        self.assertEqual(names, ["Appearance", "My Content", "People", "Smart Home", "System"])

    def test_every_setting_is_still_there(self):
        body = self.settings_body()
        for action in ("show-dashboard-text-size", "show-dashboard-theme",
                       "show-dashboard-clients-modal", "show-bluetooth-settings", "show-dashboard-matter-settings",
                       "aside-show-activity", "show-home-lighting-settings", "show-home-arming-settings",
                       "show-dashboard-users-settings", "show-pivault-devices",
                       "show-pivault-certificate", "show-contacts", "show-rss-feeds", "show-dashboard-jobs",
                       "show-pivault-network", "show-pivault-notifications", "restart-server", "show-videos"):
            self.assertIn(action, body)
        for value in ("dashboardTextSizeToggleLabel", "dashboardThemeToggleLabel",
                      "settingsJobsSummary", "settingsNotificationsSummary"):
            self.assertIn(value, body)
        for tool in ('action: "show-invite"', 'ToolTileHtml("Passwords")'):
            self.assertIn(tool, body)

    def test_client_info_is_gone(self):
        body = self.settings_body()
        for gone in ("toggle-dashboard-info", "Client Info"):
            self.assertNotIn(gone, body)

    def test_news_feeds_has_no_count_under_its_icon(self):
        self.assertNotIn("settingsRssSummary", self.settings_body())

    def test_the_old_device_tiles_moved_and_stay_admin_only(self):
        body = self.settings_body()
        for group, action, label in (("My Content", "show-pivault-devices", "Apps"),
                                     ("Smart Home", "show-dashboard-clients-modal", "Clients"),
                                     ("Smart Home", "show-dashboard-matter-settings", "Matter")):
            block = body[body.index(f'dashboardSettingsGroupHtml("{group}"'):]
            block = block[:block.index("])}")]
            line = next(l for l in block.splitlines() if f'action: "{action}"' in l)
            self.assertIn(f'label: "{label}", admin: true', line)
        self.assertNotIn('dashboardSettingsGroupHtml("Devices"', body)
        pages = (ROOT / "static/js/dashboard-settings-pages.js").read_text(encoding="utf-8")
        self.assertIn('dashboardDevicesModal: ["Apps",', pages)
        self.assertIn('dashboardClientsModal: ["Clients",', pages)
        self.assertNotIn("Android Devices", self.render)

    def test_phone_sync_runs_on_the_server(self):
        self.assertEqual(self.render.count('data-dashboard-action="pivault-device-pair"'), 1)
        self.assertEqual(self.render.count('data-dashboard-action="pivault-device-pair-qr"'), 1)
        self.assertIn('id="dashboardDevicesQr"', self.render)
        events = (ROOT / "static/js/dashboard-events.js").read_text(encoding="utf-8")
        self.assertIn('"pivault-device-pair-qr"', events)
        self.assertIn("/api/pivault/devices/pair-qr/check", (ROOT / "static/js/dashboard-actions.js").read_text(encoding="utf-8"))
        actions = (ROOT / "static/js/dashboard-actions.js").read_text(encoding="utf-8")
        for source in (self.render, actions):
            self.assertNotIn("127.0.0.1:8765", source)
            self.assertNotIn("devices/sync.py", source)

    def test_settings_icons_have_no_borders(self):
        css = (ROOT / "static/css/modals.css").read_text(encoding="utf-8")
        block = css[css.index("/* Settings: grouped grid"):]
        block = block[:block.index("@media (max-aspect-ratio: 2/3)")]
        self.assertEqual(set(re.findall(r"\bborder(?:-[a-z-]+)?:\s*([^;]+);", block)) - {"999px"}, {"0"})
        self.assertNotIn("#settingsModal .settings-item", css)

    def test_certificate_is_a_settings_row_opening_a_sub_modal(self):
        self.assertNotIn('"PiVault Certificate"', self.tools)
        self.assertIn('action: "show-pivault-certificate"', self.render)
        modal = self.render[self.render.index('<div id="dashboardCertificateModal"'):]
        modal = modal[:modal.index('<div id="dashboardUsersSettingsModal"')]
        # Same shell as the other sub-modals: one h1 title, h2 section titles, settings notes. No new classes.
        self.assertIn('<h1 id="dashboardCertificateModalTitle" class="modal-title">PiVault Certificate</h1>', modal)
        self.assertIn('class="modal-section-title">Trust on this device</h2>', modal)
        self.assertIn('href="/api/pivault/certificate/ca.crt"', modal)
        self.assertIn("${dashboardCertificateStepsHtml()}", modal)
        self.assertNotIn("<details", self.render)
        events = (ROOT / "static/js/dashboard-events.js").read_text(encoding="utf-8")
        self.assertIn('"show-pivault-certificate"', events)
        self.assertIn('["dashboardCertificateModal", "hideDashboardCertificateModal"]', events)

    def test_network_is_a_settings_row_opening_a_sub_modal(self):
        self.assertNotIn('"Network"', self.tools)
        self.assertIn('action: "show-pivault-network"', self.render)
        modal = self.render[self.render.index('<div id="dashboardNetworkModal"'):]
        modal = modal[:modal.index('<div id="dashboardUsersSettingsModal"')]
        self.assertIn('<h1 id="dashboardNetworkModalTitle" class="modal-title">Network</h1>', modal)
        self.assertIn('class="modal-section-title">Ports</h2>', modal)
        self.assertIn('class="modal-section-title">Internet jobs</h2>', modal)
        self.assertIn('data-dashboard-action="pivault-network-save"', modal)
        events = (ROOT / "static/js/dashboard-events.js").read_text(encoding="utf-8")
        for action in ("show-pivault-network", "hide-pivault-network", "pivault-network-cycle", "pivault-network-save"):
            self.assertIn(f'"{action}"', events)
        self.assertIn('["dashboardNetworkModal", "hideDashboardNetworkModal"]', events)

    def test_notifications_and_devices_are_settings_rows_opening_sub_modals(self):
        self.assertNotIn('"Android devices"', self.tools)
        events = (ROOT / "static/js/dashboard-events.js").read_text(encoding="utf-8")
        actions = (ROOT / "static/js/dashboard-actions.js").read_text(encoding="utf-8")
        for key, title in (("notifications", "Admin notifications"), ("devices", "Apps")):
            self.assertIn(f'action: "show-pivault-{key}"', self.render)
            name = key.capitalize()
            modal = self.render[self.render.index(f'<div id="dashboard{name}Modal"'):]
            modal = modal[:modal.index('<div id="dashboardUsersSettingsModal"')]
            self.assertIn(f'<h1 id="dashboard{name}ModalTitle" class="modal-title">{title}</h1>', modal)
            self.assertIn('class="modal-section-title">', modal)
            for action in (f"show-pivault-{key}", f"hide-pivault-{key}"):
                self.assertIn(f'"{action}"', events)
            self.assertIn(f'["dashboard{name}Modal", "hideDashboard{name}Modal"]', events)
            self.assertIn(f"window.showDashboard{name}Modal", actions)
            self.assertIn(f"window.hideDashboard{name}Modal", actions)

    def test_every_new_action_has_a_handler_and_a_template_user(self):
        events = (ROOT / "static/js/dashboard-events.js").read_text(encoding="utf-8")
        actions = "".join((ROOT / f"static/js/{name}.js").read_text(encoding="utf-8")
                          for name in ("dashboard-actions", "dashboard-android-sync"))
        for action in ("pivault-notification-resolve", "pivault-notifications-clear", "pivault-device-rename",
                       "pivault-device-toggle", "pivault-device-version", "pivault-device-sync"):
            self.assertIn(f'"{action}"', events)
            used = f'data-dashboard-action="{action}"' in self.render + actions or f'"{action}"' in actions
            self.assertTrue(used, action)

    def test_contacts_replaces_radicale_with_a_settings_window(self):
        self.assertNotIn("Radicale", self.tools)
        self.assertIn('action: "show-contacts"', self.settings_body())
        modal = self.render[self.render.index('<div id="dashboardContactsModal"'):]
        modal = modal[:modal.index('<div id="dashboardRssModal"')]
        self.assertIn('<h1 id="dashboardContactsModalTitle" class="modal-title">Contacts</h1>', modal)
        for title in ("Sync a device", "Your devices", "Import"):
            self.assertIn(f'class="modal-section-title">{title}</h2>', modal)
        self.assertIn('type="file" accept=".vcf,text/vcard" multiple', modal)
        events = (ROOT / "static/js/dashboard-events.js").read_text(encoding="utf-8")
        for action in ("show-contacts", "hide-contacts", "contacts-device-add", "contacts-device-remove",
                       "contacts-import"):
            self.assertIn(f'"{action}"', events)
        self.assertIn('["dashboardContactsModal", "hideDashboardContactsModal"]', events)
        actions = (ROOT / "static/js/dashboard-actions.js").read_text(encoding="utf-8")
        self.assertIn('dashboardFetch("/api/contacts/import"', actions)
        hide = actions[actions.index("window.hideDashboardContactsModal"):actions.index("window.addDashboardContactsDevice")]
        self.assertIn('dashboardContactsShowPassword("");', hide)

    def test_android_sync_is_one_grid_of_apps(self):
        devices = self.render[self.render.index('<div id="dashboardDevicesModal"'):]
        devices = devices[:devices.index('<div id="dashboardUsersSettingsModal"')]
        self.assertEqual(re.findall(r'class="modal-section-title">([^<]+)<', devices), ["Pair a phone", "Apps"])
        self.assertIn('id="dashboardDevicesApps" class="android-sync-grid"', devices)
        script = (ROOT / "static/js/dashboard-android-sync.js").read_text(encoding="utf-8")
        style = (ROOT / "static/css/style.css").read_text(encoding="utf-8")
        for icon in set(re.findall(r'icon: "([a-z]+)"', script)):
            self.assertIn(f'data-mark="{icon}"] {{ --android-sync-mark: url("../img/app-icons/{icon}.png")', style)
            self.assertTrue((ROOT / f"static/img/app-icons/{icon}.png").is_file(), icon)
        clients = (ROOT / "subsystems/pivault_admin/client_packages.py").read_text(encoding="utf-8")
        offered = re.findall(r"^(?:CLIENTS = \{| {11})'([a-z0-9]+)': \('", clients, re.M)
        self.assertEqual(re.findall(r'\{ key: "([a-z0-9]+)", name: "[^"]+", icon: "[a-z]+" \}', script), offered)
        template = (ROOT / "templates/index.html").read_text(encoding="utf-8")
        self.assertIn("js/dashboard-android-sync.js", template)
        events = (ROOT / "static/js/dashboard-events.js").read_text(encoding="utf-8")
        for action in ("android-sync-select", "android-sync-rename"):
            self.assertIn(f'"{action}"', events)
        actions = (ROOT / "static/js/dashboard-actions.js").read_text(encoding="utf-8")
        opener = actions[actions.index("window.showDashboardDevicesModal"):actions.index("window.hideDashboardDevicesModal")]
        self.assertIn("window.dashboardAndroidSync.open();", opener)
        self.assertIn("window.refreshFileServerApks?.();", opener)

    def test_settings_open_reads_each_result_from_its_own_request(self):
        actions = (ROOT / "static/js/dashboard-actions.js").read_text(encoding="utf-8")
        opener = actions[actions.index("window.showSettingsModal"):actions.index("window.hideSettingsModal")]
        calls = opener[opener.index("Promise.allSettled(["):opener.index("])\n    .then")]
        self.assertLess(calls.index("refreshStatusData"), calls.index("refreshSecurityStatus"))
        self.assertNotIn("getBluetoothStatus", calls)
        self.assertNotIn("refreshRecentActivities", calls)
        self.assertIn("const securityResult = results[1];", opener)
        self.assertIn("const statusResult = results[0];", opener)

    def test_group_membership_and_no_account_row_or_server_footer(self):
        body = self.settings_body()
        server = body[body.index('dashboardSettingsGroupHtml("System"'):]
        for label in ("Bluetooth", "Certificate"):
            self.assertIn(f'label: "{label}"', server)
        accounts = next(l for l in body.splitlines() if 'label: "Accounts"' in l)
        self.assertNotIn("admin", accounts)
        self.assertIn('<h1 id="dashboardClientsModalTitle" class="modal-title">\n              Clients', self.render)
        for gone in ("settings-account", "settingsServerUptime", "settingsServerIp", "All Devices"):
            self.assertNotIn(gone, body)

    def test_activity_is_a_link_with_no_list_on_the_settings_page(self):
        self.assertIn('action: "aside-show-activity", icon: "history", label: "Activity"', self.settings_body())
        self.assertNotIn("Recent Activity</h2>", self.settings_body())
        self.assertNotIn("settingsRecentActivity", self.render)

    def test_the_other_device_icons_have_no_sublabels(self):
        body = self.settings_body()
        for label in ("Clients", "Bluetooth", "Matter"):
            line = next(l for l in body.splitlines() if f'label: "{label}"' in l)
            self.assertNotIn("value", line, label)
        actions = (ROOT / "static/js/dashboard-actions.js").read_text(encoding="utf-8")
        self.assertNotIn("syncSettingsSystemSummaries", actions + self.render)

    def test_the_certificate_link_is_a_same_origin_api_route(self):
        self.assertIn('href="/api/pivault/certificate/ca.crt"', self.render)

    def test_certificate_steps_are_collapsed_one_platform_at_a_time(self):
        modal = self.render[self.render.index('<div id="dashboardCertificateModal"'):]
        modal = modal[:modal.index('<div id="dashboardUsersSettingsModal"')]
        self.assertIn("${dashboardCertificateStepsHtml()}", modal)
        steps = self.render[self.render.index("function dashboardCertificateStepsHtml"):]
        steps = steps[:steps.index("window.syncSettingsCertificate")]
        self.assertIn('data-dashboard-action="pivault-certificate-platform"', steps)
        self.assertIn("data-certificate-steps", steps)
        self.assertIn(" hidden>", steps)
        self.assertNotIn("<details", steps)
        actions = (ROOT / "static/js/dashboard-actions.js").read_text(encoding="utf-8")
        self.assertIn("window.toggleDashboardCertificatePlatform", actions)
        events = (ROOT / "static/js/dashboard-events.js").read_text(encoding="utf-8")
        self.assertIn('"pivault-certificate-platform"', events)

    def test_body_text_is_plain_and_settings_note_is_only_for_status(self):
        # settings-note is the warning colour: only status messages may use it.
        for name in ("Certificate", "Network", "Notifications", "Devices"):
            modal = self.render[self.render.index(f'<div id="dashboard{name}Modal"'):]
            modal = modal[:modal.index('<div id="dashboardUsersSettingsModal"')] if name != "Devices" else modal[:modal.index('<div id="dashboardUsersSettingsModal"')]
            for tag in re.findall(r'<div id="([^"]+)" class="settings-note"', modal):
                self.assertTrue(tag.endswith("Status"), tag)
            self.assertNotRegex(modal, r'<div class="settings-note"')
        actions = (ROOT / "static/js/dashboard-actions.js").read_text(encoding="utf-8")
        self.assertIn("settings-bluetooth-device-meta", actions)
        self.assertIn("settings-bluetooth-device-row", actions)


if __name__ == "__main__":
    unittest.main()
