"""Contacts: the CardDAV address that devices sync with, and each account's device passwords."""

from __future__ import annotations

import ipaddress
import time
from threading import Lock
from urllib.parse import urlsplit

from flask import Response, jsonify, redirect, request

from . import carddav, vcard
from .store import ContactStore, Full

FAILURE_LIMIT = 20
FAILURE_WINDOW_SECONDS = 15 * 60
FAILURE_KEYS = 10_000
CLOUDFLARE_HEADERS = ("Cf-Ray", "Cf-Connecting-Ip")
SEARCH_LIMIT = 6
QUERY_MAX = 100


class Failures:
    """Wrong device passwords per caller address and account, kept in memory."""

    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.lock = Lock()
        self.seen = {}

    def _recent(self, key):
        cutoff = self.clock() - FAILURE_WINDOW_SECONDS
        return [moment for moment in self.seen.get(key, ()) if moment > cutoff]

    def blocked(self, key):
        with self.lock:
            return len(self._recent(key)) >= FAILURE_LIMIT

    def record(self, key):
        with self.lock:
            if key not in self.seen and len(self.seen) >= FAILURE_KEYS:
                self.seen.pop(next(iter(self.seen)))
            self.seen[key] = self._recent(key) + [self.clock()]


def local_request():
    """True for the home network; contacts are not offered through the public tunnel."""
    if any(request.headers.get(name) for name in CLOUDFLARE_HEADERS):
        return False

    host = (urlsplit(f"//{request.host}").hostname or "").rstrip(".")

    if host.endswith(".lan"):
        return True

    try:
        return ipaddress.ip_address(host).is_private
    except ValueError:
        return False


def search(cards, query):
    """The first cards whose name, company, email or phone holds every word typed."""
    words = str(query or "")[:QUERY_MAX].casefold().split()

    if not words:
        return []

    found = []

    for card in cards:
        shown = vcard.summary(card["data"])
        text = " ".join(shown.values()).casefold()

        if shown["name"] and all(word in text for word in words):
            found.append(shown)

    return sorted(found, key=lambda item: item["name"].casefold())[:SEARCH_LIMIT]


def register_contacts_routes(app, context):
    security = context["security"]
    store = ContactStore(context["database"])
    failures = Failures()

    def encrypted():
        """HTTPS here, or handed on by the configured HTTPS proxy.

        Waitress drops X-Forwarded-Proto, so behind the proxy its address is the evidence; the proxy is the
        only way in from the network.
        """
        if request.is_secure:
            return True

        if request.headers.get("X-Forwarded-Proto", "").split(",")[-1].strip().lower() == "http":
            return False

        try:
            remote = ipaddress.ip_address(request.remote_addr or "")
        except ValueError:
            return False

        return any(remote in network for network in security.config.trusted_proxy_networks)

    def account(email):
        """The active account's creation time, or None."""
        record = security.dashboard_users().get(email)
        return None if record is None else int(record.get("created_at") or 0)

    def challenge():
        response = Response(status=401)
        response.headers["WWW-Authenticate"] = 'Basic realm="KotiBot Contacts", charset="UTF-8"'
        return response

    def available():
        if not local_request():
            return Response(status=404)
        if not encrypted():
            return Response("HTTPS is required\n", status=403)
        return None

    def dav(rest=""):
        refused = available()

        if refused is not None:
            return refused

        if request.method == "OPTIONS":
            response = Response(status=200)
            response.headers["DAV"] = "1, 3, addressbook"
            response.headers["Allow"] = carddav.ALLOW
            return response

        # Sync apps send no Origin. A web page that does is not one of them.
        if request.headers.get("Origin"):
            return Response(status=403)

        credentials = request.authorization

        if credentials is None or credentials.type != "basic":
            return challenge()

        email = str(credentials.username or "").strip().lower()
        # Per account as well as per address: behind the proxy every device can share one address.
        caller = (security.client_ip(), email[:254])

        if failures.blocked(caller):
            return Response(status=429, headers={"Retry-After": str(FAILURE_WINDOW_SECONDS)})

        created = account(email)

        if created is None or not store.check_device(email, credentials.password, created):
            failures.record(caller)
            return challenge()

        response = carddav.handle(store, email, request)
        response.headers["DAV"] = "1, 3, addressbook"
        return response

    def well_known():
        refused = available()
        return refused if refused is not None else redirect(carddav.ROOT, code=301)

    app.add_url_rule("/dav/", "contacts_dav_root", dav, methods=carddav.METHODS,
                     provide_automatic_options=False)
    app.add_url_rule("/dav/<path:rest>", "contacts_dav", dav, methods=carddav.METHODS,
                     provide_automatic_options=False)
    app.add_url_rule("/.well-known/carddav", "contacts_well_known", well_known,
                     methods=["GET", "OPTIONS", "PROPFIND"], provide_automatic_options=False)

    def person():
        """(email, creation time) of the signed-in account; paired devices have none."""
        if security.dashboard_session_principal_type() != "dashboard_user":
            return None, None

        email = str(security.dashboard_session_email() or "").strip().lower()
        return email, account(email)

    @app.get("/api/contacts/search")
    def contacts_search():
        email, created = person()

        if created is None:
            return security.error("account_required", 403)

        # Contacts stay on the home network, the same as syncing them.
        if local_request():
            payload = {"ok": True, "available": True,
                       "items": search(store.cards(email), request.args.get("q", ""))}
        else:
            payload = {"ok": True, "available": False}

        response = jsonify(payload)
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/api/contacts/devices")
    def contacts_devices():
        email, created = person()

        if created is None:
            return security.error("account_required", 403)

        return jsonify({"ok": True, "username": email, "devices": store.devices(email, created)})

    @app.post("/api/contacts/devices")
    def contacts_add_device():
        email, created = person()

        if created is None:
            return security.error("account_required", 403)

        data = request.get_json(silent=True)

        try:
            record, password = store.add_device(email, (data or {}).get("label"), created)
        except (ValueError, AttributeError):
            return security.error("device_name_required", 400)
        except Full:
            return security.error("too_many_devices", 409)

        security.audit("contacts_device_added", status=200)
        return jsonify({"ok": True, "username": email, "password": password, "device": record})

    @app.delete("/api/contacts/devices/<device_id>")
    def contacts_remove_device(device_id):
        email, created = person()

        if created is None:
            return security.error("account_required", 403)

        if not store.remove_device(email, device_id):
            return security.error("device_not_found", 404)

        security.audit("contacts_device_removed", status=200)
        return jsonify({"ok": True})

    @app.post("/api/contacts/import")
    def contacts_import():
        """The body is the text of one or more exported .vcf files, end to end."""
        email, created = person()

        if created is None:
            return security.error("account_required", 403)

        text = request.get_data(cache=False).decode("utf-8", errors="replace")
        # Files joined end to end can each start with a byte order mark.
        text = text.replace("\ufeffBEGIN:", "BEGIN:")

        try:
            counts = store.import_cards(email, [text])
        except Full:
            return security.error("too_many_contacts", 409)

        if not any(counts.values()):
            return security.error("no_contacts_found", 400)

        security.audit("contacts_imported", status=200)
        return jsonify({"ok": True, **counts})

    return {"store": store}
