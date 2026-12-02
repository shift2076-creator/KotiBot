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

# Same order the portal shows them in.
SERVICES = (
    "books", "games", "music", "videos", "documents", "wiki",
    "passwords", "photos", "radicale",
)

# What each service can offer one person. The portal's adapters decide this
# today (Navidrome shared or individual; Paperless and Vaultwarden individual
# only; the rest shared only). Individual Photos and Radicale need new adapter
# work (accounts plan phase 3), so they are not offered here yet.
MODES = {
    "books": ("shared", "none"),
    "games": ("shared", "none"),
    "music": ("shared", "isolated", "none"),
    "videos": ("shared", "none"),
    "documents": ("isolated", "none"),
    "wiki": ("shared", "none"),
    "passwords": ("isolated", "none"),
    "photos": ("shared", "none"),
    "radicale": ("shared", "none"),
}

# Start on Shared in a new account; everything else starts on No access.
SHARED_BY_DEFAULT = ("books", "games", "videos", "wiki")


def normalize_access(values) -> dict:
    """Validate a person's per-service access and fill in the defaults."""
    if values is None:
        values = {}

    if not isinstance(values, dict):
        raise ValueError("invalid service access")

    unknown = set(values) - set(SERVICES)

    if unknown:
        raise ValueError("unknown service: " + ", ".join(sorted(map(str, unknown))))

    result = {}

    for key in SERVICES:
        default = "shared" if key in SHARED_BY_DEFAULT else "none"
        mode = values.get(key, default)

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
