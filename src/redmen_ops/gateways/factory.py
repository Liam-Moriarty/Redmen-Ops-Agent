"""Builds the readers. In Phase 1 they are the made-up records, moved to today, on a hand-driven clock."""

from __future__ import annotations

import os
from datetime import datetime, time
from functools import lru_cache
from pathlib import Path

from redmen_ops.clock import SYDNEY, Clock, OffsetClock
from redmen_ops.gateways.fixture_forms import FixtureForms
from redmen_ops.gateways.fixture_simpro import FixtureSimpro
from redmen_ops.gateways.ports import FormsReader, SimproReader
from redmen_ops.settings import get_settings


@lru_cache(maxsize=1)
def _build() -> tuple[SimproReader, FormsReader, Clock]:
    settings = get_settings()
    anchor = datetime.now(SYDNEY).date()
    clock = OffsetClock(
        state_file=Path(os.environ.get("REDMEN_OPS_CLOCK_FILE", "/data/clock-offset.txt")),
        start=datetime.combine(anchor, time(7, 0), tzinfo=SYDNEY),
    )
    return (
        FixtureSimpro(settings.fixture_dir, clock=clock, anchor=anchor),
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
