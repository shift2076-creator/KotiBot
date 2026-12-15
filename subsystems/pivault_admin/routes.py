"""HTTP routes for the Admin inbox and Android devices (dashboard session)."""

from __future__ import annotations

from functools import wraps

from flask import jsonify, request

from . import client_packages, devices, notifications, phone_sync, store

PREFIX = "/api/pivault"


def register_pivault_admin_routes(app, context=None):
    security = (context or {}).get("security")

    def available():
        return store.root() is not None

    def unavailable():
        return jsonify({"ok": False, "error": "pivault_admin_unavailable"}), 503

    def user():
        email = security.dashboard_session_email() if security else ""
        return email or "dashboard"

    def json_body():
        data = request.get_json(silent=True)
        return data if isinstance(data, dict) else {}

    def guarded(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if not available():
                return unavailable()

            try:
                return view(*args, **kwargs)
            except LookupError as error:
                return jsonify({"ok": False, "error": str(error)}), 404
            except PermissionError as error:
                return jsonify({"ok": False, "error": str(error)}), 409
            except (notifications.NotificationError, devices.DeviceError) as error:
                return jsonify({"ok": False, "error": str(error)}), 400

        return wrapped

    @app.get(PREFIX + "/notifications")
    @guarded
    def pivault_notifications():
        return jsonify({"ok": True, **notifications.feed(user())})

    @app.post(PREFIX + "/notifications/seen")
    @guarded
    def pivault_notifications_seen():
        notifications.mark_seen(user(), json_body().get("ids") or [])
        return jsonify({"ok": True})

    @app.post(PREFIX + "/notifications/clear-failures")
    @guarded
    def pivault_notifications_clear():
        return jsonify({"ok": True, "cleared": notifications.clear_failures()})

    @app.post(PREFIX + "/notifications/<event_id>/resolve")
    @guarded
    def pivault_notification_resolve(event_id):
        status = notifications.resolve(user(), event_id, json_body().get("action", ""))
        return jsonify({"ok": True, "status": status}), (202 if status == "open" else 200)

    @app.get(PREFIX + "/devices")
    @guarded
    def pivault_devices():
        return jsonify({"ok": True, **devices.overview(), "clients": client_packages.client_rows()})

    @app.post(PREFIX + "/devices/<device_id>/rename")
    @guarded
    def pivault_device_rename(device_id):
        devices.rename(device_id, json_body().get("name"))
        return jsonify({"ok": True})

    @app.post(PREFIX + "/devices/<device_id>/apps/<client>")
    @guarded
    def pivault_device_app(device_id, client):
        devices.set_app(device_id, client, json_body().get("enabled"))
        return jsonify({"ok": True})

    @app.post(PREFIX + "/devices/apps/<client>/version")
    @guarded
    def pivault_device_version(client):
        devices.set_version(client, json_body().get("release", ""))
        return jsonify({"ok": True})

    @app.post(PREFIX + "/devices/pair")
    @guarded
    def pivault_device_pair():
        body = json_body()
        found = phone_sync.pair(body.get("code"), body.get("address"), body.get("connect_address"))
        return jsonify({"ok": True, **found})

    @app.post(PREFIX + "/devices/pair-qr")
    @guarded
    def pivault_device_pair_qr():
        return jsonify({"ok": True, **phone_sync.pair_qr_start()})

    @app.post(PREFIX + "/devices/pair-qr/check")
    @guarded
    def pivault_device_pair_qr_check():
        return jsonify({"ok": True, **phone_sync.pair_qr_check()})

    @app.post(PREFIX + "/devices/<device_id>/sync/<client>")
    @guarded
    def pivault_device_sync(device_id, client):
        return jsonify({"ok": True, **phone_sync.sync(device_id, client)})
