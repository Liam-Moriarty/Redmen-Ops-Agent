"""Builds the readers for the chosen data source, on a hand-driven clock.

`fixture` (the default): the made-up records, moved to the made-up day. `simpro_uat`: a replay of a past
day from Simpro UAT (`uat_simpro.py`); the clock starts at 07:00 on the replay day. Which source made the
saved data is written next to the ledger (`data-source.txt`); a start with another source or day is refused.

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
from redmen_ops.gateways.fixture_report_list import FixtureReportList, NoReportList
from redmen_ops.gateways.fixture_simpro import HANDED_OVER_FILE, FixtureSimpro
from redmen_ops.gateways.fixture_whiteboard import FixtureWhiteboard, NoWhiteboard
from redmen_ops.gateways.mcp_client import McpReader
from redmen_ops.gateways.ports import FormsReader, QualificationsReader, ReportListReader, SimproReader
from redmen_ops.gateways.uat_simpro import UatForms, UatSimpro
from redmen_ops.settings import Settings, SettingsError, get_settings

Gateways = tuple[SimproReader, FormsReader, QualificationsReader, ReportListReader, Clock]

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


SOURCE_FILE = "data-source.txt"
MIXED_DATA = (
    "The saved data was made from another data source. Remove the data volume: docker compose down -v."
)


def source_marker(settings: Settings) -> str:
    """What made the saved data: `fixture`, or `simpro_uat:<replay day>`."""
    if settings.data_source == "simpro_uat":
        return f"simpro_uat:{settings.replay_day}"
    return "fixture"


def check_source(directory: Path, source: str) -> None:
    """Refuse to start over saved data made from another source or replay day (its visit numbers belong to
    it). On the first start the source is written down. A data folder with saved data and no marker was made
    by the made-up records, before this marker existed."""
    try:
        kept = (directory / SOURCE_FILE).read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        has_data = (directory / ANCHOR_FILE).exists() or any(directory.glob("*.sqlite3"))
        kept = "fixture" if has_data else ""
    if kept and kept != source:
        raise SettingsError(MIXED_DATA)
    if not (directory / SOURCE_FILE).exists():
        directory.mkdir(parents=True, exist_ok=True)
        (directory / SOURCE_FILE).write_text(f"{source}\n", encoding="utf-8")


def _build_uat(settings: Settings) -> Gateways:
    replay_day = settings.replay_day
    if replay_day is None:  # the settings refuse this already; kept so the type is narrowed
        raise SettingsError("REDMEN_OPS_REPLAY_DAY must be a date such as 2024-11-20")
    clock = OffsetClock(state_file=clock_file(), start=made_up_start(replay_day))
    mcp = McpReader(settings.simpro_uat_url, settings.simpro_uat_key, settings.simpro_uat_company)
    return (
        UatSimpro(mcp, clock, replay_day, settings.uat_max_visits),
        UatForms(),
        NoWhiteboard(),
        NoReportList(),
        clock,
    )


@lru_cache(maxsize=1)
def _build() -> Gateways:
    settings = get_settings()
    check_source(settings.ledger_path.parent, source_marker(settings))
    if settings.data_source == "simpro_uat":
        return _build_uat(settings)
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
        FixtureWhiteboard(settings.fixture_dir, anchor=anchor),
        FixtureReportList(settings.fixture_dir, anchor=anchor),
        clock,
    )


def get_simpro() -> SimproReader:
    return _build()[0]


def get_forms() -> FormsReader:
    return _build()[1]


def get_whiteboard() -> QualificationsReader:
    return _build()[2]


def get_report_list() -> ReportListReader:
    return _build()[3]


def get_clock() -> Clock:
    return _build()[4]


def reset_gateways() -> None:
    _build.cache_clear()
