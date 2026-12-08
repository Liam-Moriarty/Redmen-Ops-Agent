"""The time source. Everything that needs "now" takes a Clock, so the made-up day can be driven by hand."""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
from typing import Protocol
from zoneinfo import ZoneInfo

SYDNEY = ZoneInfo("Australia/Sydney")


def hhmm(when: datetime) -> str:
    """A time as staff read it: hours and minutes in Sydney, for example "08:41"."""
    return when.astimezone(SYDNEY).strftime("%H:%M")


class Clock(Protocol):
    def now(self) -> datetime: ...


class SystemClock:
    def now(self) -> datetime:
        return datetime.now(SYDNEY)


class OffsetClock:
    """Adds the minutes stored in `state_file` (plain text; missing means 0).

    With `start` the clock is frozen there and only the stored minutes move it (a hand-advanced clock for the
    made-up day). Without `start` it is real time plus the stored minutes."""

    def __init__(self, state_file: Path, start: datetime | None = None) -> None:
        if start is not None and start.tzinfo is None:
            raise ValueError("start needs a time zone")
        self._state_file = state_file
        self._start = start

    def offset_minutes(self) -> int:
        try:
            return int(self._state_file.read_text(encoding="utf-8").strip() or "0")
        except FileNotFoundError:
            return 0

    def now(self) -> datetime:
        base = self._start if self._start is not None else datetime.now(SYDNEY)
        return (base + timedelta(minutes=self.offset_minutes())).astimezone(SYDNEY)
