"""The little KotiBot needs to know about a vCard; cards are stored as sent."""

from __future__ import annotations

import re
import uuid

CARD_LIMIT = 5 * 1024 * 1024
# Characters XML 1.0 cannot carry, so a card holding one could never be synced back.
_UNSENDABLE = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff￾￿]")
_CARD = re.compile(r"^BEGIN:VCARD[ \t]*$.*?^END:VCARD[ \t]*$", re.M | re.S | re.I)


class CardError(ValueError):
    pass


def properties(text):
    """[(NAME, parameters, value)] with folded lines joined and group prefixes dropped."""
    lines = []

    for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if line[:1] in (" ", "\t") and lines:
            lines[-1] += line[1:]
        elif line:
            lines.append(line)

    found = []

    for line in lines:
        quoted = False

        for index, character in enumerate(line):
            if character == '"':
                quoted = not quoted
            elif character == ":" and not quoted:
                head, value = line[:index], line[index + 1:]
                name, _, parameters = head.partition(";")
                found.append((name.rsplit(".", 1)[-1].upper(), parameters, value))
                break

    return found


def values(text, name):
    return [value for found, _, value in properties(text) if found == name.upper()]


def _plain(value):
    """A property value with vCard escapes undone, on one line."""
    return " ".join(re.sub(r"\\(.)", lambda m: " " if m[1] in "nN" else m[1], value).split())


def summary(text):
    """What a search shows for a card."""
    found = {}

    for name, _, value in properties(text):
        if name in ("FN", "ORG", "EMAIL", "TEL") and name not in found:
            if name == "ORG":
                value = ", ".join(part for part in re.split(r"(?<!\\);", value) if part)
            elif name == "TEL" and value.lower().startswith("tel:"):
                value = value[4:]

            found[name] = _plain(value)[:200]

    return {key: found.get(name, "") for key, name in
            (("name", "FN"), ("org", "ORG"), ("email", "EMAIL"), ("phone", "TEL"))}


def check(text, versions=("3.0", "4.0")):
    """Return the card's UID, or raise CardError."""
    if len(text.encode("utf-8", "replace")) > CARD_LIMIT:
        raise CardError("card is too large")

    if _UNSENDABLE.search(text):
        raise CardError("card holds control characters")

    stripped = text.strip()
    names = [(name, value.strip().upper()) for name, _, value in properties(stripped)]

    if (
        not names
        or names[0] != ("BEGIN", "VCARD")
        or names[-1] != ("END", "VCARD")
        or sum(1 for name, _ in names if name == "BEGIN") != 1
        or sum(1 for name, _ in names if name == "END") != 1
    ):
        raise CardError("not a single vCard")

    version = [value for name, value in names if name == "VERSION"]

    if len(version) != 1 or version[0] not in versions:
        raise CardError("unsupported vCard version")

    uid = [value.strip() for value in values(stripped, "UID") if value.strip()]

    if len(uid) != 1 or len(uid[0]) > 512:
        raise CardError("a card needs exactly one UID")

    return uid[0]


def split(text):
    """Every card in an exported .vcf file."""
    normal = text.lstrip("﻿").replace("\r\n", "\n").replace("\r", "\n")
    return [match.group(0).replace("\n", "\r\n") + "\r\n" for match in _CARD.finditer(normal)]


def with_uid(card):
    """The card, given a UID if an old export has none (the same card always gets the same one)."""
    if any(value.strip() for value in values(card, "UID")):
        return card

    uid = str(uuid.uuid5(uuid.NAMESPACE_URL, card))
    head, separator, tail = card.rpartition("END:VCARD")
    return f"{head}UID:{uid}\r\n{separator}{tail}"
