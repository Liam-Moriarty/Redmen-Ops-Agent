"""Release helper: print the project version or a CHANGELOG section."""

import argparse
import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def read_version(pyproject: Path) -> str:
    return str(tomllib.loads(pyproject.read_text(encoding="utf-8"))["project"]["version"])


def changelog_section(changelog: Path, version: str) -> str:
    text = changelog.read_text(encoding="utf-8")
    if version.lower() == "unreleased":
        raise LookupError("Unreleased is not a version")
    match = re.search(rf"^## \[{re.escape(version)}\][^\n]*\n(.*?)(?=^## \[|\Z)", text, re.M | re.S)
    if match is None:
        raise LookupError(f"CHANGELOG.md has no section for version {version}")
    body = match.group(1).strip()
    if not body:
        raise LookupError(f"CHANGELOG.md section for version {version} is empty")
    return body


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("version")
    notes = sub.add_parser("notes")
    notes.add_argument("version")
    args = parser.parse_args(argv)
    if args.command == "version":
        print(read_version(ROOT / "pyproject.toml"))
        return 0
    try:
        print(changelog_section(ROOT / "CHANGELOG.md", args.version))
    except LookupError as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
