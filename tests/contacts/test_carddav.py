import base64
import re
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from xml.etree import ElementTree

from flask import Flask
from waitress.proxy_headers import proxy_headers_middleware

from subsystems.contacts import carddav, maintain, vcard
from subsystems.contacts.routes import FAILURE_LIMIT, register_contacts_routes
from subsystems.contacts.store import ContactStore
from subsystems.security.kotibot_security import KotiBotSecurity, SecurityConfig, _parse_proxy_networks
from subsystems.security.security_routes import (
    CONTACTS_IMPORT_BODY_LIMIT, register_security_routes, request_body_limit, request_policy)

PASSWORD = "Str0ng!Passw0rd"
BASE = "https://kotibot.lan"
SAME = {"Sec-Fetch-Site": "same-origin", "Origin": BASE}
D, C = "{DAV:}", "{urn:ietf:params:xml:ns:carddav}"
ADA, BOB = "ada@example.com", "bob@example.com"


def card(uid="u1", name="Ada Lovelace", extra=""):
    return f"BEGIN:VCARD\r\nVERSION:3.0\r\nUID:{uid}\r\nFN:{name}\r\n{extra}END:VCARD\r\n"


class Case(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.security = KotiBotSecurity(SecurityConfig(
            base_dir=root, allowed_origins=(("https", "kotibot.lan", 443), ("https", "kotibot.app", 443))))
        self.security.add_dashboard_user(ADA, PASSWORD, role="admin")
        self.security.add_dashboard_user(BOB, PASSWORD)
        self.app = Flask(__name__)
        self.app.config["TESTING"] = True
        self.security.init_app(self.app)
        self.app.add_url_rule("/", "dashboard", lambda: "ok")
        register_security_routes(self.app, {"security": self.security})
        self.database = root / "contacts" / "contacts.sqlite3"
        self.store = register_contacts_routes(self.app, {"security": self.security, "database": self.database})["store"]
        self.client = self.app.test_client()
        self.ada = self.basic(ADA)
        self.bob = self.basic(BOB)

    def basic(self, email, password=None):
        if password is None:
            created = self.security.dashboard_users()[email]["created_at"]
            password = self.store.add_device(email, "phone", created)[1]
        return {"Authorization": "Basic " + base64.b64encode(f"{email}:{password}".encode()).decode()}

    def dav(self, method, path, auth=None, body=None, headers=None, base=BASE):
        sent = dict(self.ada if auth is None else auth)
        sent.update(headers or {})
        return self.client.open(path, method=method, data=body, headers=sent, base_url=base)

    def put(self, name, text, auth=None, **headers):
        return self.dav("PUT", carddav.BOOK + name, auth, text, {k.replace("_", "-"): v for k, v in headers.items()})

    def multi(self, response):
        self.assertEqual(response.status_code, 207, response.get_data(as_text=True))
        root = ElementTree.fromstring(response.data)
        return root, {node.findtext(D + "href"): node for node in root.findall(D + "response")}

    def sync(self, token="", auth=None):
        body = (f'<D:sync-collection xmlns:D="DAV:"><D:sync-token>{token}</D:sync-token>'
                '<D:sync-level>1</D:sync-level><D:prop><D:getetag/></D:prop></D:sync-collection>')
        return self.dav("REPORT", carddav.BOOK, auth, body)


class AccessTests(Case):
    def test_routes_use_their_own_policy(self):
        for path in ("/dav/", "/dav/books/contacts/a.vcf", "/dav", "/.well-known/carddav"):
            self.assertEqual(request_policy("PUT", path), "dav", path)
        self.assertEqual(request_policy("GET", "/api/contacts/devices"), "dashboard")

    def test_password_is_required_and_the_account_password_does_not_work(self):
        challenge = self.dav("PROPFIND", "/dav/", auth={})
        self.assertEqual(challenge.status_code, 401)
        self.assertIn("Basic", challenge.headers["WWW-Authenticate"])
        self.assertEqual(self.dav("GET", "/dav/", self.basic(ADA, PASSWORD)).status_code, 401)
        self.assertEqual(self.dav("GET", "/dav/", self.basic(ADA, "wrong")).status_code, 401)
        self.assertEqual(self.dav("GET", "/dav/").status_code, 200)

    def test_a_device_password_only_opens_its_own_account(self):
        password = base64.b64decode(self.ada["Authorization"].split()[1]).decode().split(":", 1)[1]
        self.assertEqual(self.dav("GET", "/dav/", self.basic(BOB, password)).status_code, 401)
        self.assertEqual(self.put("a.vcf", card()).status_code, 201)
        self.assertEqual(self.dav("GET", carddav.BOOK + "a.vcf", self.bob).status_code, 404)

    def test_a_device_password_never_opens_the_dashboard(self):
        response = self.client.get("/api/contacts/devices", headers=self.ada, base_url=BASE)
        self.assertEqual(response.status_code, 401)

    def test_switched_off_removed_and_recreated_accounts(self):
        self.security.set_dashboard_user_access(BOB, "none")
        self.assertEqual(self.dav("GET", "/dav/", self.bob).status_code, 401)
        self.security.set_dashboard_user_access(BOB, "user")
        self.assertEqual(self.dav("GET", "/dav/", self.bob).status_code, 200)
        self.security.remove_dashboard_user(BOB)
        self.assertEqual(self.dav("GET", "/dav/", self.bob).status_code, 401)
        self.security.add_dashboard_user(BOB, PASSWORD)
        self.security.state["dashboard_users"][BOB]["created_at"] += 10
        self.assertEqual(self.dav("GET", "/dav/", self.bob).status_code, 401)

    def test_repeated_wrong_passwords_are_refused(self):
        wrong = self.basic(ADA, "nope")
        for _ in range(FAILURE_LIMIT):
            self.assertEqual(self.dav("GET", "/dav/", wrong).status_code, 401)
        self.assertEqual(self.dav("GET", "/dav/", wrong).status_code, 429)
        self.assertEqual(self.dav("GET", "/dav/").status_code, 429)
        self.assertEqual(self.dav("GET", "/dav/", self.bob).status_code, 200)

    def test_home_network_and_https_only(self):
        self.assertEqual(self.dav("GET", "/dav/", base="https://kotibot.app").status_code, 404)
        self.assertEqual(self.dav("GET", "/dav/", headers={"Cf-Ray": "x"}).status_code, 404)
        self.assertEqual(self.dav("GET", "/dav/", base="http://kotibot.lan").status_code, 403)

    def test_behind_the_https_proxy_as_waitress_hands_it_on(self):
        # The live command sets no trusted proxy, so Waitress removes every X-Forwarded-* header.
        self.app.wsgi_app = proxy_headers_middleware(self.app.wsgi_app, clear_untrusted=True, log_untrusted=False)
        self.security.config.trusted_proxy_networks = _parse_proxy_networks("172.18.0.0/16")
        forwarded = {"X-Forwarded-Proto": "https"}

        def from_address(address):
            return self.client.get("/dav/", headers={**self.ada, **forwarded}, base_url="http://kotibot.lan",
                                   environ_overrides={"REMOTE_ADDR": address}).status_code

        self.assertEqual(from_address("172.18.0.5"), 200)
        self.assertEqual(from_address("192.168.4.20"), 403)

    def test_a_web_page_cannot_use_it(self):
        self.assertEqual(self.dav("GET", "/dav/", headers={"Origin": "https://evil.example"}).status_code, 403)

    def test_discovery_and_options(self):
        found = self.dav("PROPFIND", "/.well-known/carddav", auth={})
        self.assertEqual(found.status_code, 301)
        self.assertTrue(found.headers["Location"].endswith("/dav/"))
        options = self.dav("OPTIONS", "/dav/", auth={})
        self.assertIn("addressbook", options.headers["DAV"])
        self.assertIn("REPORT", options.headers["Allow"])

    def test_the_first_unsigned_request_is_not_logged(self):
        self.dav("PROPFIND", "/dav/", auth={})
        audit = self.security.config.audit_file
        self.assertNotIn("/dav/", audit.read_text() if audit.exists() else "")


class ProtocolTests(Case):
    def find(self, path, props, depth="0"):
        body = ('<D:propfind xmlns:D="DAV:" xmlns:C="urn:ietf:params:xml:ns:carddav"><D:prop>'
                f"{props}</D:prop></D:propfind>")
        return self.multi(self.dav("PROPFIND", path, body=body, headers={"Depth": depth}))[1]

    def test_a_client_can_walk_to_the_address_book(self):
        root = self.find("/dav/", "<D:current-user-principal/>")["/dav/"]
        principal = root.findtext(f".//{D}current-user-principal/{D}href")
        home = self.find(principal, "<C:addressbook-home-set/>")[principal]
        home = home.findtext(f".//{C}addressbook-home-set/{D}href")
        books = self.find(home, "<D:resourcetype/><D:nonsense/>", "1")
        self.assertIsNotNone(books[carddav.BOOK].find(f".//{D}resourcetype/{C}addressbook"))
        self.assertIn("404", ElementTree.tostring(books[carddav.BOOK], encoding="unicode"))

    def test_put_get_update_delete_with_etags(self):
        created = self.put("a.vcf", card(), If_None_Match="*")
        self.assertEqual(created.status_code, 201)
        etag = created.headers["ETag"]
        self.assertEqual(self.put("a.vcf", card(), If_None_Match="*").status_code, 412)
        self.assertEqual(self.put("a.vcf", card(name="New"), If_Match='"stale"').status_code, 412)
        updated = self.put("a.vcf", card(name="New"), If_Match=etag)
        self.assertEqual(updated.status_code, 204)
        got = self.dav("GET", carddav.BOOK + "a.vcf")
        self.assertEqual(got.get_data(as_text=True), card(name="New"))
        self.assertEqual(got.headers["ETag"], updated.headers["ETag"])
        self.assertEqual(self.dav("DELETE", carddav.BOOK + "a.vcf", headers={"If-Match": etag}).status_code, 412)
        self.assertEqual(self.dav("DELETE", carddav.BOOK + "a.vcf").status_code, 204)
        self.assertEqual(self.dav("GET", carddav.BOOK + "a.vcf").status_code, 404)
        self.assertEqual(self.dav("DELETE", carddav.BOOK).status_code, 403)

    def test_bad_cards_and_duplicate_uids(self):
        for text in ("hello", card() + card("u2"), card().replace("UID:u1\r\n", ""), card(name="a\x01b")):
            self.assertEqual(self.put("a.vcf", text).status_code, 403, text)
        self.assertEqual(self.put("a.vcf", card()).status_code, 201)
        self.assertEqual(self.put("b.vcf", card()).status_code, 409)

    def test_sync_reports_changes_and_deletions(self):
        self.put("a.vcf", card("1"))
        root, first = self.multi(self.sync())
        token = root.findtext(D + "sync-token")
        self.assertEqual(list(first), [carddav.BOOK + "a.vcf"])
        self.assertEqual(self.multi(self.sync(token))[1], {})
        self.put("b%20c.vcf", card("2"))
        self.dav("DELETE", carddav.BOOK + "a.vcf")
        root, changed = self.multi(self.sync(token))
        self.assertIn("404", changed[carddav.BOOK + "a.vcf"].findtext(D + "status"))
        self.assertIsNotNone(changed[carddav.BOOK + "b%20c.vcf"].find(f".//{D}getetag"))
        self.assertNotEqual(root.findtext(D + "sync-token"), token)
        self.assertEqual(self.sync("urn:kotibot:contacts:other:1").status_code, 403)

    def test_an_unchanged_card_changes_nothing(self):
        self.put("a.vcf", card())
        before = self.store.book(ADA)["rev"]
        self.assertEqual(self.put("a.vcf", card()).status_code, 204)
        self.assertEqual(self.store.book(ADA)["rev"], before)

    def test_multiget_and_search(self):
        self.put("a.vcf", card("1", extra="EMAIL;TYPE=HOME:ada@example.org\r\n"))
        self.put("b.vcf", card("2", "Charles"))
        ns = 'xmlns:D="DAV:" xmlns:C="urn:ietf:params:xml:ns:carddav"'
        prop = "<D:prop><D:getetag/><C:address-data/></D:prop>"
        got = self.multi(self.dav("REPORT", carddav.BOOK, body=f"<C:addressbook-multiget {ns}>{prop}"
                                  f"<D:href>{BASE}{carddav.BOOK}a.vcf</D:href><D:href>{carddav.BOOK}zz.vcf</D:href>"
                                  "</C:addressbook-multiget>"))[1]
        self.assertIn("Ada", got[carddav.BOOK + "a.vcf"].findtext(f".//{C}address-data"))
        self.assertIn("404", got[carddav.BOOK + "zz.vcf"].findtext(D + "status"))
        found = self.multi(self.dav("REPORT", carddav.BOOK, body=f"<C:addressbook-query {ns}>{prop}<C:filter>"
                                    '<C:prop-filter name="EMAIL"><C:text-match>EXAMPLE.ORG</C:text-match>'
                                    "</C:prop-filter></C:filter></C:addressbook-query>"))[1]
        self.assertEqual(list(found), [carddav.BOOK + "a.vcf"])

    def test_document_types_are_refused(self):
        bomb = '<!DOCTYPE x [<!ENTITY a "aaaa">]><D:propfind xmlns:D="DAV:"><D:allprop/></D:propfind>'
        for body in (bomb.encode(), bomb.encode("utf-16"), b"<oops"):
            self.assertEqual(self.dav("PROPFIND", "/dav/", body=body, headers={"Depth": "0"}).status_code, 400)
        self.assertEqual(self.dav("PROPFIND", "/dav/").status_code, 403)


class DeviceApiTests(Case):
    def signed_in(self, email):
        client = self.app.test_client()
        response = client.post("/login", data={"email": email, "password": PASSWORD}, headers=SAME, base_url=BASE)
        self.assertEqual(response.status_code, 303)
        return client

    def test_add_use_list_and_remove(self):
        client = self.signed_in(BOB)
        self.assertEqual(client.post("/api/contacts/devices", json={"label": "x"}, base_url=BASE).status_code, 403)
        added = client.post("/api/contacts/devices", json={"label": "Pixel"}, headers=SAME, base_url=BASE).get_json()
        self.assertRegex(added["password"], r"^([a-z2-9]{4}-){4}[a-z2-9]{4}$")
        auth = self.basic(BOB, added["password"].replace("-", ""))
        self.assertEqual(self.dav("GET", "/dav/", auth).status_code, 200)
        listed = client.get("/api/contacts/devices", base_url=BASE).get_data(as_text=True)
        self.assertIn("Pixel", listed)
        self.assertNotIn(added["password"], listed)
        self.assertNotIn(added["password"].encode(), self.database.read_bytes())
        self.assertEqual(self.database.stat().st_mode & 0o777, 0o600)
        other = self.signed_in(ADA)
        url = "/api/contacts/devices/" + added["device"]["id"]
        self.assertEqual(other.delete(url, headers=SAME, base_url=BASE).status_code, 404)
        self.assertEqual(client.delete(url, headers=SAME, base_url=BASE).status_code, 200)
        self.assertEqual(self.dav("GET", "/dav/", auth).status_code, 401)


class ImportApiTests(Case):
    URL = "/api/contacts/import"

    def post(self, client, body, headers=SAME):
        return client.post(self.URL, data=body, headers=headers, content_type="text/vcard", base_url=BASE)

    def signed_in(self, email):
        return DeviceApiTests.signed_in(self, email)

    def test_files_sent_end_to_end_import_into_the_signed_in_account_only(self):
        client = self.signed_in(BOB)
        body = ("\ufeff" + card("1") + "\n\ufeff" + card("2", "Two")).encode()
        first = self.post(client, body).get_json()
        self.assertEqual((first["added"], first["present"], first["rejected"]), (2, 0, 0))
        self.assertEqual(self.post(client, body).get_json()["present"], 2)
        self.assertEqual(len(self.store.cards(BOB)), 2)
        self.assertEqual(self.store.cards(ADA), [])

    def test_import_needs_a_signed_in_person_on_this_site(self):
        body = card("1").encode()
        self.assertEqual(self.post(self.app.test_client(), body).status_code, 401)
        self.assertEqual(self.post(self.app.test_client(), body, {**SAME, **self.ada}).status_code, 401)
        self.assertEqual(self.post(self.signed_in(ADA), body, {}).status_code, 403)
        self.assertEqual(self.store.cards(ADA), [])

    def test_a_file_without_contacts_and_an_oversized_one_are_refused(self):
        client = self.signed_in(ADA)
        self.assertEqual(self.post(client, b"not a contact").get_json()["error"], "no_contacts_found")
        self.assertEqual(request_body_limit(self.URL), CONTACTS_IMPORT_BODY_LIMIT)
        self.assertEqual(self.post(client, b"x" * (CONTACTS_IMPORT_BODY_LIMIT + 1)).status_code, 413)


class ImportTests(unittest.TestCase):
    def test_exported_files_import_once(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp, "export")
            folder.mkdir()
            (folder / "one.vcf").write_text(card("1") + card("2", "Two"), newline="")
            (folder / "old.vcf").write_text("﻿BEGIN:VCARD\nVERSION:2.1\nFN:No Uid\nEND:VCARD\n")
            (folder / ".Radicale.props").write_text("{}")
            database = Path(temp, "db", "contacts.sqlite3")
            for _ in range(2):
                self.assertEqual(maintain.main(["import", "Ada@Example.com", str(folder)], database=database), 0)
            cards = ContactStore(database).cards(ADA)
            self.assertEqual(len(cards), 3)
            self.assertTrue(all(vcard.values(item["data"], "UID") for item in cards))


class SearchTests(Case):
    def signed_in(self, email):
        return DeviceApiTests.signed_in(self, email)

    def found(self, query, base=BASE, **headers):
        response = self.client.get("/api/contacts/search", query_string={"q": query}, base_url=base, headers=headers)
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        return response.get_json()

    def test_search_matches_every_word_in_the_persons_own_cards_only(self):
        self.put("a.vcf", card(extra="ORG:Engines\\, Ltd;Research\r\nEMAIL:ada@engines.example\r\nTEL:tel:555-0100\r\n"))
        self.put("b.vcf", card("u2", "Grace Hopper"))
        self.put("c.vcf", card("u3", "Ada Byron"), self.bob)
        self.client = self.signed_in(ADA)
        self.assertEqual(self.found("LOVE engines")["items"], [{
            "name": "Ada Lovelace", "org": "Engines, Ltd, Research",
            "email": "ada@engines.example", "phone": "555-0100"}])
        self.assertEqual([item["name"] for item in self.found("ada")["items"]], ["Ada Lovelace"])
        self.assertEqual(self.found("  ")["items"], [])

    def test_search_stays_on_the_home_network_and_needs_a_sign_in(self):
        self.assertEqual(self.client.get("/api/contacts/search?q=a", base_url=BASE).status_code, 401)
        self.client = self.signed_in(ADA)
        self.assertEqual(self.found("ada", **{"Cf-Ray": "x"}), {"ok": True, "available": False})


if __name__ == "__main__":
    unittest.main()
