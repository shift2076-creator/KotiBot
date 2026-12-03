"""CardDAV for phones and computers: RFC 6352, RFC 6578 sync and RFC 6764 discovery.

One address book per account. Every path is relative to whoever signed in, so no
request can name another person's book.
"""

from __future__ import annotations

from email.utils import formatdate
from urllib.parse import quote, unquote, urlsplit
from xml.etree import ElementTree

from flask import Response

from . import vcard
from .store import Conflict, Full, Precondition

ROOT = "/dav/"
PRINCIPAL = "/dav/principal/"
HOME = "/dav/books/"
BOOK = "/dav/books/contacts/"
SYNC_PREFIX = "urn:kotibot:contacts:"
METHODS = ["OPTIONS", "GET", "PUT", "DELETE", "PROPFIND", "PROPPATCH", "REPORT", "MKCOL", "MOVE", "COPY"]
ALLOW = "OPTIONS, GET, HEAD, PUT, DELETE, PROPFIND, PROPPATCH, REPORT"

DAV = "DAV:"
CARD = "urn:ietf:params:xml:ns:carddav"
CS = "http://calendarserver.org/ns/"
for prefix, space in (("D", DAV), ("C", CARD), ("CS", CS)):
    ElementTree.register_namespace(prefix, space)


def tag(space, name):
    return "{%s}%s" % (space, name)


def element(name, *children, text=None, **attributes):
    node = ElementTree.Element(name, attributes)
    node.text = text
    node.extend(children)
    return node


class BadRequest(Exception):
    pass


class _NoDoctype(ElementTree.TreeBuilder):
    # No document type means no entity expansion and no external references.
    def doctype(self, name, pubid, system):
        raise BadRequest()


def parse(body):
    if b"\x00" in body:
        raise BadRequest()

    parser = ElementTree.XMLParser(target=_NoDoctype())
    try:
        parser.feed(body)
        return parser.close()
    except (ElementTree.ParseError, ValueError, LookupError):
        raise BadRequest() from None


def xml_response(root, status=207):
    body = ElementTree.tostring(root, encoding="utf-8", xml_declaration=True)
    return Response(body, status=status, content_type="application/xml; charset=utf-8")


def error_response(status, space, name, *children):
    return xml_response(element(tag(DAV, "error"), element(tag(space, name), *children)), status)


def href(path):
    return element(tag(DAV, "href"), text=quote(path))


def status_line(code):
    return element(tag(DAV, "status"), text={
        200: "HTTP/1.1 200 OK", 403: "HTTP/1.1 403 Forbidden", 404: "HTTP/1.1 404 Not Found",
    }[code])


def response_node(path, found=(), missing=(), code=200):
    node = element(tag(DAV, "response"), href(path))

    for properties, status in ((found, code), (missing, 404)):
        if properties:
            node.append(element(tag(DAV, "propstat"), element(tag(DAV, "prop"), *properties), status_line(status)))

    return node


def card_name(path):
    """The card file name in a book path, or None."""
    if not path.startswith(BOOK):
        return None

    name = path[len(BOOK):]

    if not name or "/" in name or len(name) > 200 or name in (".", "..") or not name.isprintable():
        return None

    return name


def sync_token(book):
    return f"{SYNC_PREFIX}{book['id']}:{book['rev']}"


def supported_reports(kind):
    reports = []

    if kind == "book":
        for space, name in ((CARD, "addressbook-multiget"), (CARD, "addressbook-query"), (DAV, "sync-collection")):
            reports.append(element(tag(DAV, "supported-report"), element(tag(DAV, "report"), element(tag(space, name)))))

    return element(tag(DAV, "supported-report-set"), *reports)


def collection_properties(kind, owner, book=None):
    types = [element(tag(DAV, "collection"))]
    name = {"root": "KotiBot", "principal": owner, "home": "Address books", "book": "Contacts"}[kind]

    if kind == "principal":
        types.append(element(tag(DAV, "principal")))
    if kind == "book":
        types.append(element(tag(CARD, "addressbook")))

    privileges = [
        element(tag(DAV, "privilege"), element(tag(DAV, privilege)))
        for privilege in ("read", "write", "write-content", "write-properties", "bind", "unbind")
    ]
    properties = [
        element(tag(DAV, "resourcetype"), *types),
        element(tag(DAV, "displayname"), text=name),
        element(tag(DAV, "current-user-principal"), href(PRINCIPAL)),
        element(tag(DAV, "principal-URL"), href(PRINCIPAL)),
        element(tag(DAV, "principal-collection-set"), href(ROOT)),
        element(tag(DAV, "owner"), href(PRINCIPAL)),
        element(tag(CARD, "addressbook-home-set"), href(HOME)),
        element(tag(DAV, "current-user-privilege-set"), *privileges),
        supported_reports(kind),
    ]

    if kind == "book":
        properties += [
            element(tag(DAV, "sync-token"), text=sync_token(book)),
            element(tag(CS, "getctag"), text=sync_token(book)),
            element(tag(CARD, "supported-address-data"), *[
                element(tag(CARD, "address-data-type"), **{"content-type": "text/vcard", "version": version})
                for version in ("3.0", "4.0")
            ]),
            element(tag(CARD, "max-resource-size"), text=str(vcard.CARD_LIMIT)),
            element(tag(CARD, "addressbook-description"), text="KotiBot contacts"),
        ]

    return properties


def card_properties(card, with_data=False):
    properties = [
        element(tag(DAV, "resourcetype")),
        element(tag(DAV, "getetag"), text=f'"{card["etag"]}"'),
        element(tag(DAV, "getcontenttype"), text="text/vcard; charset=utf-8"),
        element(tag(DAV, "getcontentlength"), text=str(len(card["data"].encode("utf-8")))),
        element(tag(DAV, "getlastmodified"), text=formatdate(card["modified"], usegmt=True)),
        element(tag(DAV, "current-user-principal"), href(PRINCIPAL)),
    ]

    if with_data:
        properties.append(element(tag(CARD, "address-data"), text=card["data"]))

    return properties


def requested(root):
    """(names asked for or None for all, names only)."""
    if root is None or root.find(tag(DAV, "allprop")) is not None:
        return None, False
    if root.find(tag(DAV, "propname")) is not None:
        return None, True

    prop = root.find(tag(DAV, "prop"))

    if prop is None:
        raise BadRequest()

    return [child.tag for child in prop], False


def select(path, available, wanted, names_only=False):
    if names_only:
        return response_node(path, [element(item.tag) for item in available])
    if wanted is None:
        return response_node(path, available)

    index = {item.tag: item for item in available}
    return response_node(
        path,
        [index[name] for name in wanted if name in index],
        [element(name) for name in wanted if name not in index],
    )


def card_response(card, wanted, names_only=False):
    with_data = wanted is not None and tag(CARD, "address-data") in wanted
    return select(BOOK + card["name"], card_properties(card, with_data), wanted, names_only)


def propfind(store, owner, path, body, depth):
    if depth not in ("0", "1"):
        return error_response(403, DAV, "propfind-finite-depth")

    wanted, names_only = requested(parse(body) if body.strip() else None)
    kinds = {ROOT: "root", PRINCIPAL: "principal", HOME: "home", BOOK: "book"}
    # Clients drop or add the final slash on collections.
    collection = path if path.endswith("/") else path + "/"
    multistatus = element(tag(DAV, "multistatus"))

    if collection in kinds:
        kind = kinds[collection]
        book = store.book(owner) if kind in ("home", "book") else None
        multistatus.append(select(collection, collection_properties(kind, owner, book), wanted, names_only))

        if depth == "1" and kind == "root":
            for child, child_kind in ((PRINCIPAL, "principal"), (HOME, "home")):
                multistatus.append(select(child, collection_properties(child_kind, owner), wanted, names_only))
        elif depth == "1" and kind == "home":
            multistatus.append(select(BOOK, collection_properties("book", owner, book), wanted, names_only))
        elif depth == "1" and kind == "book":
            for card in store.cards(owner):
                multistatus.append(card_response(card, wanted, names_only))

        return xml_response(multistatus)

    name = card_name(path)
    card = store.card(owner, name) if name else None

    if card is None:
        return Response(status=404)

    multistatus.append(card_response(card, wanted, names_only))
    return xml_response(multistatus)


def proppatch(path, body):
    root = parse(body)
    names = [child.tag for prop in root.iter(tag(DAV, "prop")) for child in prop]
    node = element(tag(DAV, "response"), href(path), element(
        tag(DAV, "propstat"), element(tag(DAV, "prop"), *[element(name) for name in names]), status_line(403)))
    return xml_response(element(tag(DAV, "multistatus"), node))


def _text_matches(node, value):
    sought = (node.text or "").casefold()
    value = value.casefold()
    kind = node.get("match-type", "contains")
    tests = {
        "equals": value == sought, "contains": sought in value,
        "starts-with": value.startswith(sought), "ends-with": value.endswith(sought),
    }

    if kind not in tests:
        raise BadRequest()

    return tests[kind] != (node.get("negate-condition") == "yes")


def _property_filter(node, card):
    found = vcard.values(card["data"], node.get("name", "").rsplit(".", 1)[-1])

    if node.find(tag(CARD, "is-not-defined")) is not None:
        return not found

    matches = node.findall(tag(CARD, "text-match"))

    if not matches:
        return bool(found)

    combine = all if node.get("test") == "allof" else any
    return combine(any(_text_matches(match, value) for value in found) for match in matches)


def report(store, owner, path, body):
    root = parse(body)

    if (path if path.endswith("/") else path + "/") != BOOK and card_name(path) is None:
        return error_response(403, DAV, "supported-report")

    wanted, names_only = requested(root)
    multistatus = element(tag(DAV, "multistatus"))

    if root.tag == tag(CARD, "addressbook-multiget"):
        for node in root.findall(tag(DAV, "href")):
            target = unquote(urlsplit((node.text or "").strip()).path)
            name = card_name(target)
            card = store.card(owner, name) if name else None

            if card is None:
                multistatus.append(element(tag(DAV, "response"), href(target), status_line(404)))
            else:
                multistatus.append(card_response(card, wanted, names_only))

        return xml_response(multistatus)

    if root.tag == tag(CARD, "addressbook-query"):
        conditions = root.find(tag(CARD, "filter"))

        if conditions is None:
            raise BadRequest()

        if next(conditions.iter(tag(CARD, "param-filter")), None) is not None:
            return error_response(403, CARD, "supported-filter")

        rules = conditions.findall(tag(CARD, "prop-filter"))
        combine = all if conditions.get("test") == "allof" else any
        limit = root.findtext(f"{tag(CARD, 'limit')}/{tag(CARD, 'nresults')}")
        cards = store.cards(owner)
        name = card_name(path)

        if name:
            cards = [card for card in cards if card["name"] == name]

        selected = [card for card in cards if not rules or combine(_property_filter(rule, card) for rule in rules)]

        if limit and limit.strip().isdigit():
            selected = selected[:int(limit)]

        for card in selected:
            multistatus.append(card_response(card, wanted, names_only))

        return xml_response(multistatus)

    if root.tag == tag(DAV, "sync-collection"):
        token = (root.findtext(tag(DAV, "sync-token")) or "").strip()
        book = store.book(owner)
        since = None

        if token:
            head, _, revision = token.rpartition(":")

            if head != SYNC_PREFIX + book["id"] or not revision.isdigit() or int(revision) > book["rev"]:
                return error_response(403, DAV, "valid-sync-token")

            since = int(revision)

        book, changed = store.changes(owner, since)
        limit = root.findtext(f"{tag(DAV, 'limit')}/{tag(DAV, 'nresults')}")

        if limit and limit.strip().isdigit() and len(changed) > int(limit):
            return error_response(403, DAV, "number-of-matches-within-limits")

        for card in changed:
            if card["deleted"]:
                multistatus.append(element(tag(DAV, "response"), href(BOOK + card["name"]), status_line(404)))
            else:
                multistatus.append(card_response(card, wanted, names_only))

        multistatus.append(element(tag(DAV, "sync-token"), text=sync_token(book)))
        return xml_response(multistatus)

    return error_response(403, DAV, "supported-report")


def _etags(header):
    """None when absent or '*'; otherwise the listed strong tags."""
    header = (header or "").strip()

    if not header or header == "*":
        return None

    return [item.strip().strip('"') for item in header.split(",")]


def get(store, owner, path):
    name = card_name(path)

    if name is None:
        return Response("KotiBot contacts (CardDAV)\n", content_type="text/plain; charset=utf-8") \
            if path.endswith("/") else Response(status=404)

    card = store.card(owner, name)

    if card is None:
        return Response(status=404)

    response = Response(card["data"], content_type="text/vcard; charset=utf-8")
    response.headers["ETag"] = f'"{card["etag"]}"'
    return response


def put(store, owner, path, body, headers):
    name = card_name(path)

    if name is None:
        return Response(status=403)

    try:
        data = body.decode("utf-8")
        uid = vcard.check(data)
    except (UnicodeDecodeError, vcard.CardError):
        return error_response(403, CARD, "valid-address-data")

    match = headers.get("If-Match")

    if (match or "").strip() == "*" and store.card(owner, name) is None:
        return Response(status=412)

    try:
        etag, created = store.put(
            owner, name, data, uid, if_match=_etags(match),
            if_none_match=(headers.get("If-None-Match") or "").strip() == "*")
    except Precondition:
        return Response(status=412)
    except Conflict as error:
        return error_response(409, CARD, "no-uid-conflict", href(BOOK + error.name))
    except Full:
        return Response(status=507)

    response = Response(status=201 if created else 204)
    response.headers["ETag"] = f'"{etag}"'
    return response


def delete(store, owner, path, headers):
    name = card_name(path)

    if name is None:
        return Response(status=403)

    try:
        removed = store.delete(owner, name, if_match=_etags(headers.get("If-Match")))
    except Precondition:
        return Response(status=412)

    return Response(status=204 if removed else 404)


def handle(store, owner, request):
    path, method = request.path, request.method

    try:
        if method in ("GET", "HEAD"):
            return get(store, owner, path)
        if method == "PROPFIND":
            return propfind(store, owner, path, request.get_data(), request.headers.get("Depth", "infinity"))
        if method == "REPORT":
            return report(store, owner, path, request.get_data())
        if method == "PROPPATCH":
            return proppatch(path, request.get_data())
        if method == "PUT":
            return put(store, owner, path, request.get_data(), request.headers)
        if method == "DELETE":
            return delete(store, owner, path, request.headers)
    except BadRequest:
        return Response(status=400)

    # There is one fixed address book; collections cannot be made, moved or copied.
    return Response(status=403)
