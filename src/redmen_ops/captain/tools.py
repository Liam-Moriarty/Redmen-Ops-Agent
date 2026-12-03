"""What the Captain may look at and do: five tools, none of which can change anything.

Four read; the fifth asks the Hub to start a crew, and a crew only drafts. Every result is a small plain dict
with no email address and no phone number, and lists stop at 20 rows. The number staff see as "visit" is the
visit's number in Simpro. Nothing here takes who is asking from the person: there is no such parameter.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import date, timedelta
from typing import Any

from redadair_hub_agent import request_crew

from redmen_ops.clock import SYDNEY, hhmm
from redmen_ops.deps import Deps, get_deps
from redmen_ops.domain.job_ref import DraftKind, JobRef
from redmen_ops.domain.simpro_models import Schedule
from redmen_ops.domain.visit import Visit
from redmen_ops.drafting.notice_templates import format_day
from redmen_ops.guardrails.redact import redact, redact_record
from redmen_ops.guardrails.untrusted import wrap
from redmen_ops.watch.assemble import assemble_visit
from redmen_ops.watch.events import is_real_technician

MAX_ROWS = 20
NOTE_MAX_CHARS = 600

DAY_ERROR = "I can read 'today', 'tomorrow' or a date like 2026-12-28."
NO_VISIT = "I can't find that visit."
NO_TECHNICIAN = "I can't find a technician by that name on that day."
CREW_ERROR = (
    'I can only ask for a visit notice, an "on the way" email, a "no longer on the way" email, '
    "a service report or the notes from site, for a visit I can see."
)
CREW_BUSY = "I can't ask a crew just now."
NO_REAL_TECHNICIAN = "That visit has no technician booked yet, so there is no visit notice to draft."
CREW_ASKED = "The crew will prepare it and the draft will appear for staff to check. Nothing is sent."

_ISO_DAY = re.compile(r"\d{4}-\d{2}-\d{2}")
_STEP_WORDS = {"Travelling": "Set off", "Onsite": "Arrived", "Completed": "Completed"}
_DRAFT_WORDS = {
    DraftKind.VISIT_NOTICE.value: "Visit notice",
    DraftKind.ON_THE_WAY.value: '"On the way" email',
    DraftKind.NO_LONGER_ON_THE_WAY.value: '"No longer on the way" email',
    DraftKind.VISIT_MOVED.value: '"Visit moved" email',
    DraftKind.SERVICE_REPORT.value: "Service report",
}
# crew key -> what may be asked of it -> why, in one plain sentence for the crew's record
_CREW_ASKS: dict[str, dict[str, str]] = {
    "client-notice": {
        DraftKind.VISIT_NOTICE.value: "Staff asked for a visit notice for this visit.",
        DraftKind.ON_THE_WAY.value: 'Staff asked for an "on the way" email for this visit.',
        DraftKind.NO_LONGER_ON_THE_WAY.value: 'Staff asked for a "no longer on the way" email here.',
    },
    "service-report": {DraftKind.SERVICE_REPORT.value: "Staff asked for a service report for this visit."},
    "field-notes": {"field_notes": "Staff asked for the notes from site for this visit."},
}


def _day_of(text: str, deps: Deps) -> date | None:
    word = text.strip().lower() if isinstance(text, str) else ""
    today = deps.clock.now().astimezone(SYDNEY).date()
    if word == "today":
        return today
    if word == "tomorrow":
        return today + timedelta(days=1)
    if _ISO_DAY.fullmatch(word):
        try:
            return date.fromisoformat(word)
        except ValueError:
            return None
    return None


def _steps(visit: Visit) -> list[str]:
    steps = ["Booked"]
    for status in visit.statuses:
        steps.append(f"{_STEP_WORDS.get(status.status_name, status.status_name)} {hhmm(status.date_logged)}")
    return steps


def _start_of(schedule: Schedule) -> str:
    return min((b.start_time for b in schedule.blocks), default="99:99")


def _row(visit: Visit) -> dict[str, Any]:
    return {
        "visit": visit.schedule.id,
        "site": visit.site_name,
        "technician": visit.technician_name,
        "job": visit.job.name,
        "latest_step": _steps(visit)[-1],
    }


async def _visits_on(day: date, deps: Deps, name: str = "") -> tuple[list[Visit], bool]:
    """The visits of one day (one technician's if named), up to MAX_ROWS, and whether there are more."""
    wanted = name.strip().lower()
    schedules = [
        s
        for s in await deps.simpro.list_schedules(day, day)
        if s.type == "job" and wanted in s.staff.name.lower()
    ]
    schedules.sort(key=lambda s: (_start_of(s), s.id))
    visits: list[Visit] = []
    for schedule in schedules[:MAX_ROWS]:
        visit = await assemble_visit(schedule.id, deps)
        if visit is not None:
            visits.append(visit)
    return visits, len(schedules) > MAX_ROWS


def _list_result(key: str, rows: list[dict[str, Any]], more: bool, **extra: Any) -> dict[str, Any]:
    result: dict[str, Any] = {**extra, key: rows}
    if more:
        result["more"] = True
    out: dict[str, Any] = redact_record(result)
    return out


async def list_visits(day: str = "today", technician: str = "") -> dict[str, Any]:
    """List the visits on one day with each visit's latest step, optionally only one technician's.

    Args:
        day: "today", "tomorrow" or a date such as 2026-12-28.
        technician: part of a technician's name, to see only their visits.
    """
    deps = get_deps()
    when = _day_of(day, deps)
    if when is None:
        return {"error": DAY_ERROR}
    visits, more = await _visits_on(when, deps, technician)
    return _list_result("visits", [_row(v) for v in visits], more, day=format_day(when))


async def get_visit(visit_number: int) -> dict[str, Any]:
    """Give the full picture of one visit: where it is up to, the work note, photos, signatures and test form.

    Args:
        visit_number: the number of the visit.
    """
    if isinstance(visit_number, bool) or not isinstance(visit_number, int):
        return {"error": NO_VISIT}
    visit = await assemble_visit(visit_number, get_deps())
    if visit is None:
        return {"error": NO_VISIT}
    if visit.technician_signed and visit.customer_signed:
        signed = "Technician and customer"
    elif visit.technician_signed:
        signed = "Technician only"
    elif visit.customer_signed:
        signed = "Customer only"
    else:
        signed = "Not signed"
    if visit.form is None:
        test_form = "Not filled in"
    else:
        failed = sum(1 for item in visit.form.items if item.result == "Fail")
        test_form = f"{len(visit.form.items)} items tested, {failed} failed"
    result = redact_record(
        {
            "visit": visit.schedule.id,
            "site": visit.site_name,
            "day": format_day(visit.visit_day),
            "technician": visit.technician_name,
            "contractor": visit.is_contractor,
            "job": visit.job.name,
            "job_kind": visit.job_kind.replace("_", " "),
            "steps": _steps(visit),
            "photos": len(visit.photo_names),
            "signed": signed,
            "test_form": test_form,
            "off_sick": visit.off_sick,
        }
    )
    # Redacted, then cut, then marked as a record last (never redact text that is already wrapped).
    note = redact(visit.work_note)[:NOTE_MAX_CHARS].rstrip()
    result["work_note"] = wrap("WORK NOTE", note) if note else ""
    out: dict[str, Any] = result
    return out


async def technician_day(technician: str, day: str = "today") -> dict[str, Any]:
    """Show one technician's day: their visits in time order, each with where it is up to.

    Args:
        technician: part of the technician's name.
        day: "today", "tomorrow" or a date such as 2026-12-28.
    """
    deps = get_deps()
    when = _day_of(day, deps)
    if when is None:
        return {"error": DAY_ERROR}
    if not isinstance(technician, str) or not technician.strip():
        return {"error": NO_TECHNICIAN}
    visits, more = await _visits_on(when, deps, technician)
    if not visits:
        return {"error": NO_TECHNICIAN}
    rows = [
        {
            "visit": v.schedule.id,
            "technician": v.technician_name,
            "site": v.site_name,
            "job": v.job.name,
            "steps": _steps(v),
        }
        for v in visits
    ]
    return _list_result("visits", rows, more, day=format_day(when))


async def list_waiting_drafts() -> dict[str, Any]:
    """List the drafts waiting for staff to check, newest first, with anything that needs a second look.

    Takes no arguments.
    """
    deps = get_deps()
    drafts = deps.ledger.waiting_drafts(MAX_ROWS + 1)
    rows: list[dict[str, Any]] = []
    for draft in drafts[:MAX_ROWS]:
        visit = await assemble_visit(draft.schedule_id, deps)
        rows.append(
            {
                "visit": draft.schedule_id,
                "site": visit.site_name if visit is not None else "a site I can't see",
                "kind": _DRAFT_WORDS.get(draft.kind, draft.kind.replace("_", " ").capitalize()),
                "drafted_at": hhmm(draft.created_at),
                "to_check": list(draft.problems),
            }
        )
    return _list_result("waiting_drafts", rows, len(drafts) > MAX_ROWS)


async def ask_crew(crew: str, visit_number: int, what: str) -> dict[str, Any]:
    """Ask a crew to prepare a draft for one visit; the draft appears for staff to check and nothing is sent.

    Args:
        crew: "client-notice", "service-report" or "field-notes".
        visit_number: the number of the visit.
        what: for client-notice "visit_notice", "on_the_way" or "no_longer_on_the_way";
            for service-report "service_report"; for field-notes "field_notes".
    """
    asks = _CREW_ASKS.get(crew) if isinstance(crew, str) else None
    if (
        asks is None
        or not isinstance(what, str)
        or what not in asks
        or isinstance(visit_number, bool)
        or not isinstance(visit_number, int)
    ):
        return {"error": CREW_ERROR}
    visit = await assemble_visit(visit_number, get_deps())
    if visit is None:
        return {"error": CREW_ERROR}
    if what == DraftKind.VISIT_NOTICE.value and not is_real_technician(visit.schedule.staff):
        return {"error": NO_REAL_TECHNICIAN}  # the same test the look uses before a notice
    try:
        request_crew(crew, str(JobRef(visit_number, what)), why=asks[what])
    except RuntimeError:
        return {"error": CREW_BUSY}
    return {
        "asked": True,
        "visit": visit_number,
        "note": CREW_ASKED,
    }


READ_TOOLS: tuple[Callable[..., Any], ...] = (
    list_visits,
    get_visit,
    technician_day,
    list_waiting_drafts,
    ask_crew,
)
ALLOWED_TOOL_NAMES = frozenset(f.__name__ for f in READ_TOOLS)
