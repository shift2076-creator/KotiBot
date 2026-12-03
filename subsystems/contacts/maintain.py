"""Import exported contacts into an account.

    python -m subsystems.contacts.maintain import someone@example.com FILE_OR_FOLDER...

Folders are searched for .vcf files. A contact already in the account is skipped.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from server_core.paths import build_runtime_paths

from .store import ContactStore


def vcf_files(sources):
    for source in sources:
        source = Path(source)

        if source.is_dir():
            yield from sorted(path for path in source.rglob("*") if path.suffix.lower() == ".vcf" and path.is_file())
        elif source.is_file():
            yield source
        else:
            raise SystemExit(f"Not found: {source}")


def main(arguments=None, database=None):
    parser = argparse.ArgumentParser(prog="subsystems.contacts.maintain")
    commands = parser.add_subparsers(dest="command", required=True)
    importer = commands.add_parser("import", help="add contacts from .vcf files")
    importer.add_argument("email")
    importer.add_argument("sources", nargs="+")
    options = parser.parse_args(arguments)
    database = database or build_runtime_paths(Path(__file__).resolve().parents[2]).contacts_database
    files = list(vcf_files(options.sources))
    counts = ContactStore(database).import_cards(
        options.email.strip().lower(), (path.read_text(encoding="utf-8", errors="replace") for path in files))
    print(f"files read {len(files)}, added {counts['added']}, already there {counts['present']}, "
          f"rejected {counts['rejected']}")
    return 1 if counts["rejected"] or not files else 0


if __name__ == "__main__":
    raise SystemExit(main())
