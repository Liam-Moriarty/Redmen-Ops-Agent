"""Builds the readers. In Phase 1: the made-up records, moved to the made-up day, on a hand-driven clock.

The made-up day is chosen once: on the first start it is today, and it is written next to the ledger
(`fixture-anchor.txt`). Every later start reuses it, so a restart on a later calendar day does not move the
records (the ledger remembers the day each visit was first seen; moving the records would make every visit
look moved). `docker compose down -v` removes the ledger, the clock offset and the made-up day together.
"""

from __future__ import annotations

import os
from datetime import date, datetime, time
from functools import lru_cache
from pathlib import Path

from redmen_ops.clock import SYDNEY, Clock, OffsetClock
from redmen_ops.gateways.fixture_forms import FixtureForms
from redmen_ops.gateways.fixture_simpro import HANDED_OVER_FILE, FixtureSimpro
from redmen_ops.gateways.ports import FormsReader, SimproReader
from redmen_ops.settings import get_settings

ANCHOR_FILE = "fixture-anchor.txt"
DAY_STARTS = time(7, 0)


def today_in_sydney() -> date:
    return datetime.now(SYDNEY).date()


def read_anchor(directory: Path) -> date | None:
    """The made-up day kept in `directory`, or None before the first start."""
    try:
        text = (directory / ANCHOR_FILE).read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise ValueError(
            "The made-up day file is not a date. Remove the data volume: docker compose down -v."
        ) from None


def fixture_anchor(directory: Path, today: date) -> date:
    """The kept made-up day; on the first start, `today`, written down for every later start."""
    kept = read_anchor(directory)
    if kept is not None:
        return kept
    directory.mkdir(parents=True, exist_ok=True)
    (directory / ANCHOR_FILE).write_text(f"{today.isoformat()}\n", encoding="utf-8")
    return today


def made_up_start(anchor: date) -> datetime:
    """07:00 on the made-up day, Sydney time: where the hand-driven clock starts."""
    return datetime.combine(anchor, DAY_STARTS, tzinfo=SYDNEY)


def clock_file() -> Path:
    return Path(os.environ.get("REDMEN_OPS_CLOCK_FILE", "/data/clock-offset.txt"))


@lru_cache(maxsize=1)
def _build() -> tuple[SimproReader, FormsReader, Clock]:
    settings = get_settings()
    anchor = fixture_anchor(settings.ledger_path.parent, today_in_sydney())
    clock = OffsetClock(state_file=clock_file(), start=made_up_start(anchor))
    return (
        FixtureSimpro(
            settings.fixture_dir,
            clock=clock,
            anchor=anchor,
            handed_over=settings.ledger_path.parent / HANDED_OVER_FILE,
        ),
        FixtureForms(settings.fixture_dir, anchor=anchor),
        clock,
    )


def get_simpro() -> SimproReader:
    return _build()[0]


def get_forms() -> FormsReader:
    return _build()[1]


def get_clock() -> Clock:
    return _build()[2]


def reset_gateways() -> None:
    _build.cache_clear()
