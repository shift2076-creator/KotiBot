import base64
import hashlib
import json
import os
import tempfile
import unittest
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from flask import Flask

from subsystems.pivault_admin import client_packages as cp
from subsystems.pivault_admin import devices, notifications, phone_sync, store
from subsystems.pivault_admin.routes import register_pivault_admin_routes
from subsystems.security.security_routes import request_policy

CINEMA = {"movie_key": "nosferatu", "source_url": "https://archive.org/details/x", "source_md5": "a" * 32,
          "actual_bytes": 5, "estimated_bytes": 4, "maximum_bytes": 9, "minimum_bytes": 1, "height": 720,
          "tolerance_percent": 20, "reference_minutes": 90}


class Base(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        base = Path(self.folder.name)
        patcher = mock.patch.dict(os.environ, {
            "KOTIBOT_PIVAULT_ADMIN_DIR": str(base / "admin"),
            "KOTIBOT_PIVAULT_NOTIFICATIONS": str(base / "notes"),
            "KOTIBOT_PIVAULT_CLIENTS": str(base / "clients"),
        })
        patcher.start()
        self.addCleanup(patcher.stop)
        self.notes = base / "notes"
        (self.notes / "inbox").mkdir(parents=True)

    def drop(self, event, name=None):
        (self.notes / "inbox" / ((name or event["id"]) + ".json")).write_text(json.dumps(event))


def cinema_event():
    details = dict(CINEMA)
    event_id = hashlib.sha256(json.dumps(details, sort_keys=True).encode()).hexdigest()
    return {"version": 1, "id": event_id, "source": "cinema", "kind": "cinema.filesize", "level": "warning",
            "title": "Filesize", "message": "check", "details": details,
            "created_at": datetime.now(timezone.utc).isoformat()}


class NotificationTests(Base):
    def test_valid_outbox_file_is_imported_and_removed(self):
        event = cinema_event()
        self.drop(event)
        feed = notifications.feed("a@b.c")
        self.assertEqual(feed["open_count"], 1)
        self.assertEqual(feed["unread_count"], 1)
        self.assertEqual(list((self.notes / "inbox").iterdir()), [])

    def test_tampered_or_misnamed_files_are_kept_and_ignored(self):
        event = cinema_event()
        event["details"]["actual_bytes"] = 6
        self.drop(event)
        self.drop(cinema_event(), name="wrong")
        self.assertEqual(notifications.feed("a")["open_count"], 0)
        self.assertEqual(len(list((self.notes / "inbox").iterdir())), 2)

    def test_cinema_approval_writes_decision_and_closes(self):
        event = cinema_event()
        self.drop(event)
        notifications.feed("a")
        self.assertEqual(notifications.resolve("a@b.c", event["id"], "approve"), "resolved")
        decision = json.loads((self.notes / "decisions" / (event["id"] + ".json")).read_text())
        self.assertEqual((decision["action"], decision["id"]), ("approve", event["id"]))
        with self.assertRaises(PermissionError):
            notifications.resolve("a", event["id"], "skip")

    def test_plain_notice_resolves_only_with_resolve(self):
        key = notifications.notify("maintenance", "k", "Title", "Body")
        with self.assertRaises(notifications.NotificationError):
            notifications.resolve("a", key, "approve")
        self.assertEqual(notifications.resolve("a", key, "resolve"), "resolved")

    def test_notify_deduplicates_and_cinema_cannot_be_forged(self):
        first = notifications.notify("clients", "same", "T", "M")
        self.assertEqual(first, notifications.notify("clients", "same", "T", "M"))
        self.assertEqual(notifications.feed("a")["open_count"], 1)
        with self.assertRaises(notifications.NotificationError):
            notifications.notify("cinema", "k", "T", "M", kind="cinema.filesize")

    def test_seen_clears_unread_and_clear_failures_leaves_cinema(self):
        notifications.notify("clients", "w", "T", "M", level="warning")
        self.drop(cinema_event())
        feed = notifications.feed("a")
        notifications.mark_seen("a", [item["id"] for item in feed["items"]])
        self.assertEqual(notifications.feed("a")["unread_count"], 0)
        self.assertEqual(notifications.clear_failures(), 1)
        self.assertEqual(notifications.feed("a")["open_count"], 1)


def apk_bytes():
    path = Path(tempfile.mkdtemp()) / "x.apk"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("AndroidManifest.xml", "x")
    return path.read_bytes()


def release_for(client, data, version="1.0.0"):
    return {"version": version, "sha256": hashlib.sha256(data).hexdigest(), "size": len(data),
            "url": "https://f-droid.org/repo/org.adaway_1.apk", "release_url": "https://f-droid.org/packages/org.adaway/"}


class ClientPackageTests(Base):
    def test_release_validation_rules(self):
        good = release_for("adaway", b"x")
        self.assertEqual(cp.validate_release("adaway", good), good)
        for change in ({"version": "1.0.0rc1"}, {"sha256": "zz"}, {"size": 0},
                       {"url": "https://evil.example/repo/org.adaway_1.apk"},
                       {"url": "http://f-droid.org/repo/org.adaway_1.apk"}):
            with self.assertRaises(cp.ValidationError):
                cp.validate_release("adaway", {**good, **change})

    def test_package_checks_reject_wrong_hash_and_non_apk(self):
        data = apk_bytes()
        release = {**release_for("adaway", data), "client": "adaway"}
        target = Path(self.folder.name) / "p.apk"
        target.write_bytes(data)
        cp.verify_package(target, release)
        with self.assertRaises(cp.ValidationError):
            cp.verify_package(target, {**release, "sha256": "0" * 64})
        junk = Path(self.folder.name) / "j.apk"
        junk.write_bytes(b"not a zip")
        with self.assertRaises(cp.ValidationError):
            cp.verify_package(junk, {**release, "sha256": hashlib.sha256(b"not a zip").hexdigest(), "size": 9})

    def run_night(self, data, version="1.0.0"):
        release = release_for("adaway", data, version)

        def fake_discover(client):
            if client == "adaway":
                return release
            raise cp.ValidationError("offline")

        def fake_fetch(row, progress=None):
            target = cp.release_path(row)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            return target

        with mock.patch.object(cp, "discover", fake_discover), mock.patch.object(cp, "fetch", fake_fetch):
            return cp.maintain()

    def test_night_publishes_newest_and_reports_failed_checks_once(self):
        data = apk_bytes()
        errors = self.run_night(data)
        self.assertIn("jellyfin", errors)
        self.assertNotIn("adaway", errors)
        row = {r["key"]: r for r in cp.client_rows()}["adaway"]
        self.assertEqual((row["current"], row["available"], row["status"]), ("1.0.0", True, "Up to date"))
        self.run_night(data)
        warnings = [i for i in notifications.feed("a")["items"] if i["source"] == "clients"]
        self.assertEqual(len(warnings), len(errors))

    def test_older_release_never_replaces_a_newer_current(self):
        self.run_night(apk_bytes(), "2.0.0")
        self.run_night(apk_bytes() + b"", "1.0.0")
        self.assertEqual({r["key"]: r for r in cp.client_rows()}["adaway"]["current"], "2.0.0")

    def test_offline_mode_pauses_everything(self):
        settings = Path(self.folder.name) / "site.json"
        settings.write_text(json.dumps({"offline_mode": True}))
        with mock.patch.dict(os.environ, {"KOTIBOT_SITE_SETTINGS": str(settings)}):
            with mock.patch.object(cp, "discover", side_effect=AssertionError("must not run")):
                self.assertEqual(cp.maintain(), [])


class ApprovedApp(Base):
    """One approved app with a local copy."""

    def setUp(self):
        super().setUp()
        self.data = apk_bytes()
        release = release_for("adaway", self.data)
        cp.record_release("adaway", release)
        self.row = {**release, "client": "adaway"}
        target = cp.release_path(self.row)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(self.data)
        with store.connect() as db:
            self.release_id = db.execute("SELECT id FROM client_releases").fetchone()[0]
        devices.set_version("adaway", self.release_id)


class DeviceTests(ApprovedApp):
    def test_identify_is_stable_and_report_validates(self):
        first = devices.identify({"android_id": "a" * 16, "model": "Pixel"})
        again = devices.identify({"android_id": "a" * 16, "model": "Pixel 9"})
        self.assertEqual(first["id"], again["id"])
        self.assertEqual(set(first["apps"]), set(devices.DEVICE_PACKAGES))
        with self.assertRaises(devices.DeviceError):
            devices.identify({"android_id": "../x"})
        devices.report(first["id"], {"apps": {"adaway": {"state": "enabled", "version": "1.0.0"}}})
        app = [a for a in devices.overview()["devices"][0]["apps"] if a["client"] == "adaway"][0]
        self.assertEqual((app["state"], app["on_phone"]), ("enabled", "1.0.0"))
        with self.assertRaises(devices.DeviceError):
            devices.report(first["id"], {"apps": {"davx5": {"state": "enabled"}}})
        with self.assertRaises(devices.DeviceError):
            devices.report(first["id"], {"apps": {"adaway": {"state": "weird"}}})

    def test_manifest_only_lists_current_local_copies(self):
        path = devices.manifest()["apps"]["adaway"]["path"]
        path.unlink()
        self.assertEqual(devices.manifest()["apps"], {})

    def test_rename_toggle_and_revert(self):
        device = devices.identify({"android_id": "b" * 16})
        devices.rename(device["id"], "Kitchen phone")
        devices.set_app(device["id"], "adaway", False)
        info = devices.overview()["devices"][0]
        self.assertEqual(info["name"], "Kitchen phone")
        self.assertFalse([a for a in info["apps"] if a["client"] == "adaway"][0]["enabled"])
        with self.assertRaises(devices.DeviceError):
            devices.rename(device["id"], " ")
        with self.assertRaises(devices.DeviceError):
            devices.set_app(device["id"], "davx5", True)
        with self.assertRaises(LookupError):
            devices.set_version("adaway", "0" * 64)

    def test_rows_left_by_a_dropped_client_are_ignored(self):
        device = devices.identify({"android_id": "c" * 16})
        with store.connect() as db:
            for client in ("firefox", "davx5"):
                db.execute("INSERT INTO client_releases (id, client, version, sha256, size, url, release_url, discovered_at) "
                           "VALUES (?,?,?,?,?,?,?,?)", (client * 8, client, "1.0.0", "0" * 64, 1, "u", "r", "2026-01-01"))
                db.execute("INSERT INTO client_packages (client, current_id, latest_id) VALUES (?,?,?)",
                           (client, client * 8, client * 8))
                db.execute("INSERT INTO device_apps (device_id, client) VALUES (?,?)", (device["id"], client))
        self.assertEqual(set(devices.manifest()["apps"]), {"adaway"})
        self.assertNotIn("davx5", devices.identify({"android_id": "c" * 16})["apps"])
        self.assertEqual({a["client"] for a in devices.overview()["devices"][0]["apps"]}, set(devices.DEVICE_PACKAGES))
        self.assertEqual({r["key"] for r in cp.client_rows()}, set(cp.CLIENTS))
        with mock.patch.object(cp, "discover", side_effect=cp.ValidationError("offline")), \
                mock.patch.object(cp, "fetch", lambda release, progress=None: None):
            self.assertEqual(set(cp.maintain()) - set(cp.CLIENTS), set())


class PhoneSyncTests(ApprovedApp):
    ID = "d" * 16

    def adb(self, paired_service="", online=True):
        calls = []

        def run(*args, timeout=60):
            calls.append(args)
            joined = " ".join(args)
            if args == ("devices",):
                return "List of devices attached\n" + ("192.168.4.20:40000\tdevice\n" if online else "")
            if args == ("mdns", "services"):
                return paired_service
            if args[0] == "pair":
                return "Successfully paired to " + args[1]
            if "android_id" in joined:
                return self.ID + "\n"
            if "pm path" in joined:
                return ""
            if " install " in joined:
                return "Success"
            if "pm enable" in joined:
                return "Package org.adaway new state: enabled"
            return "Pixel\n"

        patches = [mock.patch.object(phone_sync, "run", run), mock.patch.object(phone_sync, "FIND_SECONDS", 1)]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        return calls

    def test_code_alone_pairs_a_phone_found_on_the_network(self):
        calls = self.adb("adb-x\t_adb-tls-pairing._tcp.\t192.168.4.20:37123\n")
        self.assertEqual(phone_sync.pair("123456"), {"paired": True, "need": ""})
        self.assertIn(("pair", "192.168.4.20:37123", "123456"), calls)
        self.assertEqual(len(devices.overview()["devices"]), 1)

    def test_qr_pairs_the_phone_that_scanned_it_and_only_it(self):
        self.adb()
        made = phone_sync.pair_qr_start()
        self.assertTrue(base64.b64decode(made["qr"]).startswith(b"<?xml"))
        name, password = phone_sync._QR["name"], phone_sync._QR["password"]
        self.assertRegex(name, r"^kotibot-[0-9a-f]{8}$")
        self.assertRegex(password, r"^[0-9]{6}$")
        # Another phone's pairing service is ignored; nothing is paired until the QR's own name shows up.
        calls = self.adb("studio-other\t_adb-tls-pairing._tcp.\t192.168.4.99:40001\n")
        self.assertEqual(phone_sync.pair_qr_check(), {"paired": False})
        self.assertFalse(any(call[0] == "pair" for call in calls))
        calls = self.adb("%s\t_adb-tls-pairing._tcp.\t192.168.4.20:37123\n" % name)
        self.assertEqual(phone_sync.pair_qr_check(), {"paired": True, "need": ""})
        self.assertIn(("pair", "192.168.4.20:37123", password), calls)
        with self.assertRaises(devices.DeviceError):
            phone_sync.pair_qr_check()

    def test_an_expired_qr_cannot_pair(self):
        self.adb("x\t_adb-tls-pairing._tcp.\t192.168.4.20:37123\n")
        phone_sync.pair_qr_start()
        phone_sync._QR["until"] = 0
        with self.assertRaises(devices.DeviceError):
            phone_sync.pair_qr_check()

    def test_asks_for_an_address_only_when_the_search_fails(self):
        self.adb()
        self.assertEqual(phone_sync.pair("123456"), {"paired": False, "need": "address"})
        for bad in ("8.8.8.8:5555", "127.0.0.1:5555", "phone:5555"):
            with self.assertRaises(devices.DeviceError):
                phone_sync.pair("123456", bad)
        with self.assertRaises(devices.DeviceError):
            phone_sync.pair("12; rm")

    def test_sync_installs_the_checked_copy_and_records_it(self):
        calls = self.adb()
        phone = devices.identify({"android_id": self.ID})
        self.assertEqual(phone_sync.sync(phone["id"], "adaway"), {"state": "enabled", "version": "1.0.0"})
        self.assertTrue(any("install" in call for call in calls))

    def test_a_changed_server_copy_is_not_installed(self):
        calls = self.adb()
        phone = devices.identify({"android_id": self.ID})
        devices.manifest()["apps"]["adaway"]["path"].write_bytes(b"tampered")
        with self.assertRaises(devices.DeviceError):
            phone_sync.sync(phone["id"], "adaway")
        self.assertFalse(any("install" in call for call in calls))

    def test_an_unreachable_phone_says_what_to_do(self):
        self.adb(online=False)
        phone = devices.identify({"android_id": self.ID})
        with self.assertRaisesRegex(devices.DeviceError, "Wireless debugging"):
            phone_sync.sync(phone["id"], "adaway")

    def test_adb_uses_a_private_socket_and_key_folder(self):
        environment = phone_sync._environment()
        self.assertTrue(environment["ADB_SERVER_SOCKET"].startswith("localfilesystem:"))
        self.assertEqual(Path(environment["HOME"]), store.root() / "adb")


class RouteTests(Base):
    def setUp(self):
        super().setUp()
        app = Flask(__name__)
        security = mock.Mock()
        security.dashboard_session_email.return_value = "me@home.lan"
        register_pivault_admin_routes(app, {"security": security})
        self.client = app.test_client()

    def test_phone_routes_are_admin_only_and_report_errors(self):
        self.assertEqual(request_policy("GET", "/api/pivault/devices"), "admin")
        reply = self.client.post("/api/pivault/devices/pair", json={"code": "nope"})
        self.assertEqual(reply.status_code, 400)
        self.assertIn("six digits", reply.get_json()["error"])

    def test_inbox_round_trip_over_http(self):
        event = cinema_event()
        (self.notes / "inbox" / (event["id"] + ".json")).write_text(json.dumps(event))
        feed = self.client.get("/api/pivault/notifications").get_json()
        self.assertEqual(feed["open_count"], 1)
        reply = self.client.post("/api/pivault/notifications/%s/resolve" % event["id"], json={"action": "skip"})
        self.assertEqual(reply.status_code, 200)
        again = self.client.post("/api/pivault/notifications/%s/resolve" % event["id"], json={"action": "skip"})
        self.assertEqual(again.status_code, 409)
        bad = self.client.post("/api/pivault/notifications/%s/resolve" % ("0" * 64), json={"action": "resolve"})
        self.assertEqual(bad.status_code, 404)

    def test_unconfigured_returns_503(self):
        with mock.patch.dict(os.environ, {"KOTIBOT_PIVAULT_ADMIN_DIR": ""}):
            self.assertEqual(self.client.get("/api/pivault/notifications").status_code, 503)


if __name__ == "__main__":
    unittest.main()
