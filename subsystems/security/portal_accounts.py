"""Move the portal's accounts into KotiBot's one account store.

Pure helpers: password-hash checking for the portal's Django format, the
per-service access rules (same choices the portal's Add User offers), and the
validation of one exported portal account. Nothing here touches disk.
"""
import base64
import hashlib
import hmac

DJANGO_PBKDF2 = "pbkdf2_sha256"
MAX_ITERATIONS = 5_000_000

# KotiBot's own two pages. Unlike the app services, KotiBot enforces these.
HOME_KEYS = ("kotibot_controls", "kotibot_monitor")

# Everything KotiBot itself enforces: its two Smart Home pages and Contacts (a person's own cards).
OWN_KEYS = HOME_KEYS + ("contacts",)

# KotiBot's own pages first, then the apps in the order the portal shows them.
SERVICES = HOME_KEYS + (
    "books", "games", "music", "videos", "documents", "wiki",
    "passwords", "photos", "contacts",
)

# Services that no longer exist. An old account or export may still carry them; they are ignored, never saved.
RETIRED_SERVICES = ("radicale",)

# What each service can offer one person. The portal's adapters decide this
# for the apps (Navidrome and Lychee shared or individual; KotiBot makes
# each individual Library account itself; Paperless
# and Vaultwarden individual only; the rest shared only).
MODES = {
    "kotibot_controls": ("off", "on"),
    "kotibot_monitor": ("off", "on"),
    "books": ("shared", "isolated", "none"),
    "games": ("shared", "none"),
    "music": ("shared", "isolated", "none"),
    "videos": ("shared", "none"),
    "documents": ("isolated", "none"),
    "wiki": ("shared", "none"),
    "passwords": ("isolated", "none"),
    "photos": ("shared", "isolated", "none"),
    "contacts": ("isolated", "none"),
}

# Start on Shared in a new account. KotiBot's pages start Off, Password Manager and
# Contacts start Individual, and everything else starts on No access.
SHARED_BY_DEFAULT = ("books", "games", "videos", "wiki")


def default_mode(key) -> str:
    if key in HOME_KEYS:
        return "off"

    if key in ("passwords", "contacts"):
        return "isolated"

    return "shared" if key in SHARED_BY_DEFAULT else "none"


def saved_access(values) -> dict:
    """An existing account's choices as they apply today.

    Accounts saved before KotiBot's pages had a setting keep both on, and an
    account with no Password Manager or Contacts choice keeps them Individual.
    """
    result = {key: "on" for key in HOME_KEYS}
    result["contacts"] = "isolated"

    if isinstance(values, dict):
        result.update(values)

    result.setdefault("passwords", "isolated")

    return result


def normalize_access(values) -> dict:
    """Validate a person's per-service access and fill in the defaults."""
    if values is None:
        values = {}

    if not isinstance(values, dict):
        raise ValueError("invalid service access")

    unknown = set(values) - set(SERVICES) - set(RETIRED_SERVICES)

    if unknown:
        raise ValueError("unknown service: " + ", ".join(sorted(map(str, unknown))))

    result = {}

    for key in SERVICES:
        mode = values.get(key, default_mode(key))

        if mode not in MODES[key]:
            raise ValueError(f"{key}: {mode} is not available")

        result[key] = mode

    return result


def django_hash_well_formed(value) -> bool:
    parts = str(value or "").split("$")

    if len(parts) != 4 or parts[0] != DJANGO_PBKDF2 or not all(parts):
        return False

    try:
        return 0 < int(parts[1]) <= MAX_ITERATIONS
    except ValueError:
        return False


def verify_django_pbkdf2(password: str, encoded: str) -> bool:
    if not django_hash_well_formed(encoded):
        return False

    _, iterations, salt, expected = str(encoded).split("$")

    try:
        digest = hashlib.pbkdf2_hmac(
            "sha256",
            str(password or "").encode("utf-8"),
            salt.encode("utf-8"),
            int(iterations),
        )
    except (ValueError, OverflowError):
        return False

    actual = base64.b64encode(digest).decode("ascii")

    return hmac.compare_digest(actual, expected)


def clean_portal_account(row) -> dict:
    """One exported portal account, checked. Raises ValueError with the reason."""
    if not isinstance(row, dict):
        raise ValueError("not an account")

    email = str(row.get("email") or "").strip().lower()

    if not email or "@" not in email or len(email) > 254:
        raise ValueError("no valid email")

    role = str(row.get("role") or "").strip().lower()

    if role not in ("admin", "user"):
        raise ValueError("role must be admin or user")

    password_hash = str(row.get("password_hash") or "")

    if not django_hash_well_formed(password_hash):
        raise ValueError("password hash is not in the portal's format")

    name = " ".join(str(row.get("display_name") or "").split())[:80]

    return {
        "email": email,
        "display_name": name,
        "role": role,
        "active": bool(row.get("is_active", True)),
        "password_hash": password_hash,
        "service_access": normalize_access(row.get("service_access") or {}),
        "vault_user_id": str(row.get("vault_user_id") or "")[:64],
    }
