"""The four fixed client notices. Plain text, no language model: only the facts change."""

from __future__ import annotations

from datetime import date

from redmen_ops.domain.job_ref import DraftKind
from redmen_ops.domain.visit import Visit
from redmen_ops.drafting.notice_checklist import HEADER, SIGN_OFF
from redmen_ops.rules import Rules

__all__ = ["HEADER", "first_draft", "format_day", "notice_facts"]

CONFIRM_LINE = "A reply to this email confirms the visit."
NO_TIME_LINE = "We cannot give an arrival time yet."

_WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
_MONTHS = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)


def format_day(d: date) -> str:
    """For example `Monday 28 December 2026`."""
    return f"{_WEEKDAYS[d.weekday()]} {d.day} {_MONTHS[d.month - 1]} {d.year}"


def _check_days(kind: DraftKind, new_day: date | None, old_day: date | None) -> None:
    if kind is DraftKind.VISIT_MOVED and (new_day is None or old_day is None):
        raise ValueError("A moved-visit notice needs both the old day and the new day.")


def notice_facts(
    kind: DraftKind, visit: Visit, new_day: date | None = None, old_day: date | None = None
) -> dict[str, str]:
    """The facts a notice is built from, as the checklist needs to see them."""
    _check_days(kind, new_day, old_day)
    return {
        "kind": kind.value,
        "contact_name": visit.contact_name,
        "site_name": visit.site_name,
        "technician_name": visit.technician_name,
        "visit_day": format_day(visit.visit_day),
        "new_day": format_day(new_day) if new_day else "",
        "old_day": format_day(old_day) if old_day else "",
    }


def _frame(visit: Visit, subject: str, body: str) -> str:
    to_line = f"To: [{visit.contact_name}, {visit.site_name}]"
    greeting = f"Hello {visit.contact_given_name},"
    return f"{HEADER}\n{to_line}\nSubject: {subject}\n\n{greeting}\n\n{body}\n\n{SIGN_OFF}"


def first_draft(
    kind: DraftKind,
    visit: Visit,
    rules: Rules,
    new_day: date | None = None,
    old_day: date | None = None,
) -> str:
    """The notice text for `kind`. A moved visit needs `new_day` and `old_day`."""
    _check_days(kind, new_day, old_day)
    site = visit.site_name
    name = visit.technician_name
    day = format_day(visit.visit_day)
    contractor = f"our contractor {name}" if visit.is_contractor else name
    will_be = f"Your technician will be {contractor}."
    if kind is DraftKind.VISIT_NOTICE:
        lines = "\n".join(rules.notice_lines_for(visit.job))
        body = (
            f"Redmen Fire Protection has booked a technician visit to {site} on {day}.\n\n"
            f"{will_be} {NO_TIME_LINE}\n\n{lines}\n\n{CONFIRM_LINE}"
        )
        return _frame(visit, f"Technician visit on {day} - {site}", body)
    if kind is DraftKind.ON_THE_WAY:
        who = f"Our contractor, {name}," if visit.is_contractor else f"Your technician, {name},"
        return _frame(visit, f"Your technician is on the way - {site}", f"{who} is on the way to {site} now.")
    if kind is DraftKind.NO_LONGER_ON_THE_WAY:
        who = f"our contractor, {name}," if visit.is_contractor else f"your technician, {name},"
        body = (
            f"Earlier we told you that {who} was on the way to {site}. "
            "The technician is no longer on the way. We will contact you about a new day."
        )
        return _frame(visit, f"Change to today's technician visit - {site}", body)
    if kind is DraftKind.VISIT_MOVED and new_day is not None and old_day is not None:
        new_text, old_text = format_day(new_day), format_day(old_day)
        body = (
            f"The technician visit to {site} booked for {old_text} has moved to {new_text}. "
            f"{will_be} {NO_TIME_LINE}\n\n{CONFIRM_LINE}"
        )
        return _frame(visit, f"Your technician visit has moved to {new_text} - {site}", body)
    raise ValueError(f"No notice template for {kind.value}.")
