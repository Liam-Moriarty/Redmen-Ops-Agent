"""The fixed client notices and the two emails after no approval. Plain text, no model: only facts change."""

from __future__ import annotations

from datetime import date

from redmen_ops.domain.job_ref import DraftKind
from redmen_ops.domain.visit import Visit
from redmen_ops.drafting.notice_checklist import DECLINED_TO, SIGN_OFF
from redmen_ops.guardrails.redact import redact
from redmen_ops.rules import Rules

__all__ = ["first_draft", "format_day", "notice_facts"]

CONFIRM_LINE = "A reply to this email confirms the visit."
NO_TIME_LINE = "We cannot give an arrival time yet."
NO_REASON = "No reason given"
_REASON_CHARS = 600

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


def _reason_text(reason: str | None) -> str:
    """The client's reason on one line with contact details removed, or the line saying none was given."""
    one_line = " ".join(redact(reason or "").split())[:_REASON_CHARS]
    return one_line or NO_REASON


def notice_facts(
    kind: DraftKind,
    visit: Visit,
    new_day: date | None = None,
    old_day: date | None = None,
    reason: str | None = None,
) -> dict[str, str]:
    """The facts a notice is built from, as the checklist needs to see them."""
    _check_days(kind, new_day, old_day)
    facts = {
        "kind": kind.value,
        "contact_name": visit.contact_name,
        "site_name": visit.site_name,
        "technician_name": visit.technician_name,
        "visit_day": format_day(visit.visit_day),
        "new_day": format_day(new_day) if new_day else "",
        "old_day": format_day(old_day) if old_day else "",
    }
    if kind is DraftKind.DECLINED:
        facts["job_number"] = str(visit.job.id)
        facts["reason"] = _reason_text(reason)
    return facts


def _frame(visit: Visit, subject: str, body: str) -> str:
    to_line = f"To: [{visit.contact_name}, {visit.site_name}]"
    greeting = f"Hello {visit.contact_given_name},"
    return f"{to_line}\nSubject: {subject}\n\n{greeting}\n\n{body}\n\n{SIGN_OFF}"


def first_draft(
    kind: DraftKind,
    visit: Visit,
    rules: Rules,
    new_day: date | None = None,
    old_day: date | None = None,
    reason: str | None = None,
) -> str:
    """The notice text for `kind`. A moved visit needs both days; a declined one takes the `reason`."""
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
    if kind is DraftKind.ASK_WHY:
        body = (
            f"We noticed that the technician visit to {site} on {day} has not been approved. "
            "We would be grateful if you could tell us the reason, so that we can arrange the next step. "
            "Thank you for your help."
        )
        return _frame(visit, f"Your technician visit on {day} - {site}", body)
    if kind is DraftKind.DECLINED:
        body = (
            f"The client has not approved the visit notice for job {visit.job.id}.\n\n"
            f"Site: {site}\nVisit day: {day}\n"
            f'Reason given by the client: "{_reason_text(reason)}"\n\n'
            "Please follow up with the client."
        )
        subject = f"Visit not approved - job {visit.job.id} - {site}"
        return f"To: {DECLINED_TO}\nSubject: {subject}\n\n{body}\n\n{SIGN_OFF}"
    raise ValueError(f"No notice template for {kind.value}.")
