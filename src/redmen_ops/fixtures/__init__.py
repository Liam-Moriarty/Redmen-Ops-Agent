"""The made-up Simpro and Redadair Forms records, and the loader that moves them to a chosen day."""

from __future__ import annotations

import json
import re
from datetime import date, timedelta
from pathlib import Path
from typing import Any

BASE_DAY = date(2026, 12, 28)
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_DATE_TIME = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:\d{2})")


def _shift(node: Any, delta: timedelta) -> Any:
    if isinstance(node, dict):
        return {key: _shift(value, delta) for key, value in node.items()}
    if isinstance(node, list):
        return [_shift(item, delta) for item in node]
    if isinstance(node, str):
        if _DATE.fullmatch(node):
            return (date.fromisoformat(node) + delta).isoformat()
        if _DATE_TIME.fullmatch(node):  # whole days only: the time and the offset stay as written
            return (date.fromisoformat(node[:10]) + delta).isoformat() + node[10:]
    return node


def load_fixture_set(directory: Path, anchor: date) -> dict[str, list[dict[str, Any]]]:
    """Read every JSON file under `directory` (keyed by file name); move all dates so BASE_DAY is `anchor`."""
    delta = anchor - BASE_DAY
    return {
        path.stem: _shift(json.loads(path.read_text(encoding="utf-8")), delta)
        for path in sorted(directory.rglob("*.json"))
    }
