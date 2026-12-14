"""When a client gets a visit notice: the one rule, shared by the Client notice crew's look and its run.

Every booked visit gets a notice (agentic notice flow, 14 Dec 2026):

| The visit is ...                  | The notice goes out ...                                 |
|-----------------------------------|---------------------------------------------------------|
| more than 4 weeks away            | on the day the visit is 4 weeks away                    |
| 4 weeks or less away              | straight away                                           |
| today or already past             | never: nothing to tell                                  |

A send day on a Saturday or Sunday moves to the Monday, but only if that Monday is still before the visit;
a notice is never held past the visit.

Pure: no reads, no clock. The caller passes Sydney dates.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from enum import StrEnum

from redmen_ops.rules import NoticeRules

_SATURDAY = 5


class NoticeWhen(StrEnum):
    WAIT = "wait"
    SEND = "send"
    PASSED = "passed"


@dataclass(frozen=True)
class NoticePlan:
    when: NoticeWhen
    send_on: date | None  # None only when the visit day has come


_PASSED = NoticePlan(NoticeWhen.PASSED, None)


def _off_the_weekend(day: date, visit_day: date) -> date:
    # rule 4 (confirmed by Fernando, 10 Dec 2026): a Saturday or Sunday send day moves to the Monday,
    # unless that Monday is not before the visit
    if day.weekday() >= _SATURDAY:
        monday = day + timedelta(days=7 - day.weekday())
        if monday < visit_day:
            return monday
    return day


def plan_notice(
    issued: date | None, booked_seen: date, visit_day: date, today: date, rules: NoticeRules
) -> NoticePlan:
    """The day the notice should go out, and whether that day has come.

    `issued` and `booked_seen` are kept for the callers: since every job gets a notice, the timing counts
    from today and the visit day only."""
    if today >= visit_day:
        return _PASSED
    earliest = visit_day - timedelta(days=rules.window_max_days)
    send_on = _off_the_weekend(max(earliest, today), visit_day)
    if today < send_on:
        return NoticePlan(NoticeWhen.WAIT, send_on)
    return NoticePlan(NoticeWhen.SEND, send_on)
