"""The only way a visit and an action travel through a card button: a short, strictly checked text."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from enum import StrEnum


class EventKind(StrEnum):
    ASSIGNED = "assigned"
    TRAVELLING = "travelling"
    ONSITE = "onsite"
    FIELD_NOTES = "field_notes"
    COMPLETED = "completed"
    MOVED = "moved"
    CANCELLED = "cancelled"  # not emitted in Phase 1: the made-up records hold no deleted schedule
    STOPPED = "stopped"
    NO_ARRIVAL = "no_arrival"  # set off, and no arrival within the rules' limit


class DraftKind(StrEnum):
    VISIT_NOTICE = "visit_notice"
    ON_THE_WAY = "on_the_way"
    NO_LONGER_ON_THE_WAY = "no_longer_on_the_way"
    VISIT_MOVED = "visit_moved"
    SERVICE_REPORT = "service_report"
    ASK_WHY = "ask_why"
    DECLINED = "declined"
    TEST_SHEET = "test_sheet"


# A visit that was already booked when Redmen Ops was connected: it gets its visit notice under this name,
# because the Hub only notes what its first look finds and never works those items.
BOOKED_EARLIER = "booked_earlier"
# The job notes carry a call request: the technician calls the client before going.
CALL_AHEAD = "call_ahead"
# The visit is near and the client has not approved the notice: staff are warned.
NO_APPROVAL = "no_approval"
# The card that shows, and lets staff change, who asks for a report at this visit's site.
REPORT_LIST = "report_list"


class BadJobRef(ValueError):
    """The text is not a job reference."""


_FORM = re.compile(r"[0-9]{1,10}:[a-z_]{3,24}(:[0-9]{4}-[0-9]{2}-[0-9]{2})?")
_WHAT = (
    frozenset(k.value for k in EventKind)
    | frozenset(k.value for k in DraftKind)
    | {BOOKED_EARLIER, CALL_AHEAD, NO_APPROVAL, REPORT_LIST}
)
_WITH_DAY = frozenset({EventKind.MOVED.value, DraftKind.VISIT_MOVED.value})


@dataclass(frozen=True)
class JobRef:
    schedule_id: int
    what: str
    day: date | None = None

    @classmethod
    def parse(cls, text: str) -> JobRef:
        if not isinstance(text, str) or _FORM.fullmatch(text) is None:
            raise BadJobRef("not a job reference")
        parts = text.split(":")
        what = parts[1]
        if what not in _WHAT:
            raise BadJobRef("unknown kind in a job reference")
        day: date | None = None
        if len(parts) == 3:
            try:
                day = date.fromisoformat(parts[2])
            except ValueError:
                raise BadJobRef("bad day in a job reference") from None
        if (day is not None) != (what in _WITH_DAY):
            raise BadJobRef("a day belongs to a moved visit only")
        return cls(schedule_id=int(parts[0]), what=what, day=day)

    def __str__(self) -> str:
        base = f"{self.schedule_id}:{self.what}"
        return f"{base}:{self.day.isoformat()}" if self.day is not None else base
