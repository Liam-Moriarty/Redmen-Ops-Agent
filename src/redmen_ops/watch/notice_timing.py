"""When a client gets a visit notice: the one rule, shared by the Client notice crew's look and its run.

From the job's issued date ("when the job came in") and the visit day (decision 9, `CLAUDE.md`):

| The visit is ...                  | The notice goes out ...                                 |
|-----------------------------------|---------------------------------------------------------|
| more than 4 weeks away            | on the day the visit is 4 weeks away                    |
| 2 to 4 weeks away                 | straight away                                           |
| less than 2 weeks away            | 2 days after the job came in, if still before the visit |
| not even that fits                | never: the technician or the OSA calls before going     |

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
    TOO_LATE = "too_late"


@dataclass(frozen=True)
class NoticePlan:
    when: NoticeWhen
    send_on: date | None  # None only when it is too late for a notice


_TOO_LATE = NoticePlan(NoticeWhen.TOO_LATE, None)


def _send_day(base: date, visit_day: date, rules: NoticeRules) -> date:
    gap = (visit_day - base).days
    if gap > rules.window_max_days:
        return visit_day - timedelta(days=rules.window_max_days)
    if gap >= rules.window_min_days:
        return base
    return base + timedelta(days=rules.late_gap_days)


def _off_the_weekend(day: date) -> date:
    # working rule 4 (held question, 9 Dec 2026): a Saturday or Sunday send day moves to the Monday
    if day.weekday() >= _SATURDAY:
        return day + timedelta(days=7 - day.weekday())
    return day


def plan_notice(
    issued: date | None, booked_seen: date, visit_day: date, today: date, rules: NoticeRules
) -> NoticePlan:
    """The day the notice should go out, and whether that day has come.

    `issued` is the job's issued date (None: counted from `booked_seen`); `booked_seen` is the first day
    Redmen Ops saw the visit booked."""
    base = issued or booked_seen
    send_on: date | None = _send_day(base, visit_day, rules)
    if send_on is not None and booked_seen > send_on:
        # working rule 1 (held question, 9 Dec 2026): booked after its notice day, worked out from the booking
        far_enough = (visit_day - booked_seen).days >= rules.min_days_before_visit
        send_on = booked_seen if far_enough else None
    if send_on is not None:
        send_on = _off_the_weekend(send_on)
    if send_on is None or send_on >= visit_day or today >= visit_day:
        return _TOO_LATE
    if today < send_on:
        return NoticePlan(NoticeWhen.WAIT, send_on)
    return NoticePlan(NoticeWhen.SEND, send_on)
