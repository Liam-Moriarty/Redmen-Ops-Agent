"""What the Captain may look at and do: ten tools, none of which can change anything.

Seven read; three ask the Hub to start a crew, and a crew only drafts or shows a card. Every result is a small
plain dict with no email address and no phone number, and lists stop at 20 rows. The number staff see as
"visit" is the visit's number in Simpro. Nothing here takes who is asking from the person: there is no such
parameter.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import date, datetime, time, timedelta
from typing import Any

from redadair_hub_agent import request_crew

from redmen_ops.clock import SYDNEY, hhmm
from redmen_ops.deps import Deps, get_deps
from redmen_ops.domain.job_ref import REPORT_LIST, DraftKind, EventKind, JobRef
from redmen_ops.domain.simpro_models import MobileStatusLog, Schedule
from redmen_ops.domain.visit import Visit
from redmen_ops.drafting.notice_templates import format_day
from redmen_ops.guardrails.redact import redact, redact_record
from redmen_ops.guardrails.untrusted import wrap
from redmen_ops.watch.assemble import assemble_visit
from redmen_ops.watch.events import STEP_NAMES, is_real_technician, stops_of
from redmen_ops.watch.jobs import STATE_WORDS, JobLine, JobState, in_board_order, job_line, job_lines
from redmen_ops.watch.report_list import named_report_list

MAX_ROWS = 20
NOTE_MAX_CHARS = 600

DAY_ERROR = "I can read 'today', 'tomorrow' or a date like 2026-12-28."
NO_VISIT = "I can't find that visit."
NO_TECHNICIAN = "I can't find a technician by that name on that day."
CREW_ERROR = (
    'I can only ask for a visit notice, an "on the way" email, a "no longer on the way" email, '
    "a test sheet email, a service report or the notes from site, for a visit I can see."
)
CREW_BUSY = "I can't ask a crew just now."
NO_REAL_TECHNICIAN = "That visit has no technician booked yet, so there is no visit notice to draft."
CREW_ASKED = "The crew will prepare it and the draft will appear for staff to check. Nothing is sent."

JOB_STATUS_ERROR = (
    'I can list jobs that are "not_scheduled" (no technician yet), "booked" (booked, waiting for the client '
    'or approved), "waiting_for_client", "approved", "declined" (declined by the client), "in_progress", '
    '"completed" or "all".'
)
_BOOKED_GROUP = frozenset({JobState.BOOKED, JobState.WAITING_FOR_CLIENT, JobState.APPROVED})
NO_JOB = "I can't find that job."
CARD_ERROR = "I can show the job board, the jobs waiting for a technician, or one job I can see."
LIST_CARD_ASKED = "The card will appear in a moment. The list changes only when staff press a button on it."
CARD_ASKED = "The card will appear in a moment."

_ISO_DAY = re.compile(r"\d{4}-\d{2}-\d{2}")
_STEP_WORDS = {"Travelling": "Set off", "Onsite": "Arrived", "Completed": "Completed"}
_DRAFT_WORDS = {
    DraftKind.VISIT_NOTICE.value: "Visit notice",
    DraftKind.ON_THE_WAY.value: '"On the way" email',
    DraftKind.NO_LONGER_ON_THE_WAY.value: '"No longer on the way" email',
    DraftKind.VISIT_MOVED.value: '"Visit moved" email',
    DraftKind.SERVICE_REPORT.value: "Service report",
    DraftKind.TEST_SHEET.value: "Test sheet email",
}
# crew key -> what may be asked of it -> why, in one plain sentence for the crew's record
_CREW_ASKS: dict[str, dict[str, str]] = {
    "client-notice": {
        DraftKind.VISIT_NOTICE.value: "Staff asked for a visit notice for this visit.",
        DraftKind.ON_THE_WAY.value: 'Staff asked for an "on the way" email for this visit.',
        DraftKind.NO_LONGER_ON_THE_WAY.value: 'Staff asked for a "no longer on the way" email here.',
    },
    "service-report": {
        DraftKind.SERVICE_REPORT.value: "Staff asked for a service report for this visit.",
        DraftKind.TEST_SHEET.value: "Staff asked for the test sheet email for this visit.",
    },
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


async def _statuses_today(deps: Deps) -> list[MobileStatusLog]:
    day_start = datetime.combine(deps.clock.now().astimezone(SYDNEY).date(), time.min, tzinfo=SYDNEY)
    return await deps.simpro.list_mobile_status(day_start)


def _steps(visit: Visit, statuses_today: list[MobileStatusLog], deps: Deps) -> list[str]:
    """Every step of the visit in time order, with "No longer on the way" when the technician left for
    another job instead (the same rule as the progress card)."""
    limit = timedelta(minutes=deps.rules.no_arrival_minutes)
    steps = [(s.date_logged, _STEP_WORDS.get(s.status_name, s.status_name)) for s in visit.statuses]
    if visit.visit_day == deps.clock.now().astimezone(SYDNEY).date():
        stops = stops_of(visit.statuses, statuses_today, deps.clock.now(), limit)
        steps.extend((s.date_logged, STEP_NAMES[EventKind.STOPPED]) for s in stops)
    return ["Booked", *(f"{word} {hhmm(at)}" for at, word in sorted(steps, key=lambda step: step[0]))]


def _start_of(schedule: Schedule) -> str:
    return min((b.start_time for b in schedule.blocks), default="99:99")


def _row(visit: Visit, steps: list[str]) -> dict[str, Any]:
    return {
        "visit": visit.schedule.id,
        "site": visit.site_name,
        "technician": visit.technician_name,
        "job": visit.job.name,
        "latest_step": steps[-1],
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
    statuses = await _statuses_today(deps)
    rows = [_row(v, _steps(v, statuses, deps)) for v in visits]
    return _list_result("visits", rows, more, day=format_day(when))


async def get_visit(visit_number: int) -> dict[str, Any]:
    """Give the full picture of one visit: where it is up to, the work note, photos, signatures and test form.

    Args:
        visit_number: the number of the visit.
    """
    if isinstance(visit_number, bool) or not isinstance(visit_number, int):
        return {"error": NO_VISIT}
    deps = get_deps()
    visit = await assemble_visit(visit_number, deps)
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
            "steps": _steps(visit, await _statuses_today(deps), deps),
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
    statuses = await _statuses_today(deps)
    rows = [
        {
            "visit": v.schedule.id,
            "technician": v.technician_name,
            "site": v.site_name,
            "job": v.job.name,
            "steps": _steps(v, statuses, deps),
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
            for service-report "test_sheet" (the email with the technician's signed test sheet) or
            "service_report"; for field-notes "field_notes".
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


def _job_row(line: JobLine) -> dict[str, Any]:
    return {
        "job": line.job_id,
        "site": line.site_name,
        "name": line.name,
        "status": STATE_WORDS[line.state],
        "up_to": line.where,
    }


def _day_or_none(day: date | None) -> str:
    return format_day(day) if day is not None else "not recorded"


async def list_jobs(status: str = "not_scheduled") -> dict[str, Any]:
    """List the jobs by where they are up to. A job is not scheduled until a technician is booked on it.

    Args:
        status: "not_scheduled" (no technician booked yet); "booked" (a technician is booked: includes visits
            waiting for the client and visits the client approved, not the ones the client declined);
            "waiting_for_client" (the notice was sent and the client has not answered); "approved" (the client
            approved); "declined" (the client declined); "in_progress"; "completed"; or "all".
    """
    word = status.strip().lower() if isinstance(status, str) else ""
    if word != "all" and word not in {s.value for s in JobState}:
        return {"error": JOB_STATUS_ERROR}
    lines = in_board_order(await job_lines(get_deps()))
    if word != "all":
        wanted = _BOOKED_GROUP if word == JobState.BOOKED.value else {JobState(word)}
        lines = [line for line in lines if line.state in wanted]
    rows = [_job_row(line) for line in lines[:MAX_ROWS]]
    return _list_result("jobs", rows, len(lines) > MAX_ROWS, count=len(lines))


async def get_job(job_number: int) -> dict[str, Any]:
    """Give everything known about one job: the site, where it is up to, its dates and its visits.

    Args:
        job_number: the number of the job.
    """
    if isinstance(job_number, bool) or not isinstance(job_number, int):
        return {"error": NO_JOB}
    line = await job_line(job_number, get_deps())
    if line is None:
        return {"error": NO_JOB}
    out: dict[str, Any] = redact_record(
        {
            **_job_row(line),
            "issued": _day_or_none(line.issued),
            "due": _day_or_none(line.due),
            "visits": [
                {"visit": v.visit_id, "technician": v.technician, "day": format_day(v.day)}
                for v in line.visits[:MAX_ROWS]
            ],
        }
    )
    return out


async def show_jobs_card(what: str = "job_board", job_number: int = 0) -> dict[str, Any]:
    """Put a card up for staff: the job board, the jobs waiting for a technician, or one job.

    Args:
        what: "job_board" (every job and where it is up to), "jobs_to_schedule" or "job".
        job_number: the number of the job, for "job" only.
    """
    deps = get_deps()
    day = deps.clock.now().astimezone(SYDNEY).date().isoformat()
    if what == "job_board":
        ref, why = f"board:{day}", "Staff asked for the job board."
    elif what == "jobs_to_schedule":
        ref, why = f"to_schedule:{day}", "Staff asked for the jobs waiting for a technician."
    elif what == "job" and isinstance(job_number, int) and not isinstance(job_number, bool):
        if await job_line(job_number, deps) is None:
            return {"error": NO_JOB}
        ref, why = f"job:{job_number}", "Staff asked for this job."
    else:
        return {"error": CARD_ERROR}
    try:
        request_crew("job-board", ref, why=why)
    except RuntimeError:
        return {"error": CREW_BUSY}
    return {"asked": True, "note": CARD_ASKED}


async def who_gets_reports() -> dict[str, Any]:
    """List who asks for a test sheet or a service report after a visit: clients, sites and single visits.

    Takes no arguments. A whole client is named by its sites.
    """
    rows = [
        {
            "who": {"client": "The whole client", "site": "One site", "visit": f"Visit {entry.visit_id}"}[
                entry.level
            ],
            "site": name,
            "asks_for": entry.document,
            "how_often": entry.when,
        }
        for entry, name in await named_report_list(get_deps())
    ]
    return _list_result("who_gets_reports", rows[:MAX_ROWS], len(rows) > MAX_ROWS)


async def show_report_list_card(visit_number: int) -> dict[str, Any]:
    """Put up the card where staff add or remove who asks for a test sheet or a service report at a site.

    You cannot change the list yourself: staff press the buttons on the card.

    Args:
        visit_number: the number of any visit at that site.
    """
    if isinstance(visit_number, bool) or not isinstance(visit_number, int):
        return {"error": NO_VISIT}
    if await assemble_visit(visit_number, get_deps()) is None:
        return {"error": NO_VISIT}
    try:
        request_crew(
            "service-report",
            str(JobRef(visit_number, REPORT_LIST)),
            why="Staff asked to see or change who asks for reports at this site.",
        )
    except RuntimeError:
        return {"error": CREW_BUSY}
    return {"asked": True, "visit": visit_number, "note": LIST_CARD_ASKED}


READ_TOOLS: tuple[Callable[..., Any], ...] = (
    list_visits,
    get_visit,
    technician_day,
    list_waiting_drafts,
    ask_crew,
    list_jobs,
    get_job,
    show_jobs_card,
    who_gets_reports,
    show_report_list_card,
)
ALLOWED_TOOL_NAMES = frozenset(f.__name__ for f in READ_TOOLS)
