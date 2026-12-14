"""When staff are warned that the client has not approved a visit: a pure rule, no I/O.

No approval means no visit, so staff hear some working days before it if the notice is unanswered.
"""

from __future__ import annotations

from datetime import date, timedelta

from redmen_ops.rules import Rules
from redmen_ops.store.ledger import Approval


def warning_day(visit_day: date, rules: Rules) -> date:
    """The visit day stepped back `approval_warning_days` working days (Monday visit: Thursday before)."""
    day = visit_day
    left = rules.notice.approval_warning_days
    while left > 0:
        day -= timedelta(days=1)
        if day.weekday() in rules.scheduling.working_days:
            left -= 1
    return day


def needs_warning(visit_day: date, today: date, state: Approval | None, urgent: bool, rules: Rules) -> bool:
    """True when the client is still to answer, the job is not urgent, and the warning day has come."""
    if urgent or state != "waiting":
        return False
    return warning_day(visit_day, rules) <= today < visit_day
