"""Readers for the Whiteboard list of qualifications: the made-up list, and none at all (Simpro UAT)."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from redmen_ops.domain.whiteboard_models import Qualifications
from redmen_ops.fixtures import load_fixture_set


class FixtureWhiteboard:
    def __init__(self, directory: Path, anchor: date) -> None:
        records = load_fixture_set(directory, anchor)["qualifications"]
        self._rows = [Qualifications.model_validate(r) for r in records]

    async def list_qualifications(self) -> list[Qualifications] | None:
        return list(self._rows)


class NoWhiteboard:
    """There is no list to read (Simpro UAT has none)."""

    async def list_qualifications(self) -> list[Qualifications] | None:
        return None
