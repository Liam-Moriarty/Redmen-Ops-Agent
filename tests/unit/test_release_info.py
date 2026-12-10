import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("release_info", ROOT / "scripts" / "ci" / "release_info.py")
assert _spec and _spec.loader
release_info = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(release_info)

CHANGELOG = """# Changelog

## [Unreleased]

Nothing yet.

## [0.2.0] - 2026-12-10

### Added
- a thing

## [0.1.0] - 2026-12-03

- first
"""


def test_read_version(tmp_path: Path) -> None:
    f = tmp_path / "pyproject.toml"
    f.write_text('[project]\nname = "x"\nversion = "0.2.0"\n')
    assert release_info.read_version(f) == "0.2.0"


def test_changelog_section_found(tmp_path: Path) -> None:
    f = tmp_path / "CHANGELOG.md"
    f.write_text(CHANGELOG)
    assert release_info.changelog_section(f, "0.2.0") == "### Added\n- a thing"


def test_changelog_section_missing_raises(tmp_path: Path) -> None:
    f = tmp_path / "CHANGELOG.md"
    f.write_text(CHANGELOG)
    with pytest.raises(LookupError):
        release_info.changelog_section(f, "9.9.9")


def test_unreleased_is_not_a_version(tmp_path: Path) -> None:
    f = tmp_path / "CHANGELOG.md"
    f.write_text(CHANGELOG)
    with pytest.raises(LookupError):
        release_info.changelog_section(f, "Unreleased")


def test_real_repo_version_matches_changelog() -> None:
    version = release_info.read_version(ROOT / "pyproject.toml")
    assert release_info.changelog_section(ROOT / "CHANGELOG.md", version)
