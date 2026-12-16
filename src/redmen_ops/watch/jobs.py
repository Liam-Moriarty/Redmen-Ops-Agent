"""Where each job is up to, read from Simpro: the core of the Job board crew. No model, no writes.

A job is "not scheduled" until a real technician is booked on it. After that the line follows the job's
current visit: today's if there is one, else the next one ahead, else the last one behind.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from enum import StrEnum
from typing import TYPE_CHECKING

from redmen_ops.clock import SYDNEY, hhmm
from redmen_ops.domain.simpro_models import Job, MobileStatusLog, Schedule, status_belongs_to
from redmen_ops.drafting.notice_templates import format_day
from redmen_ops.store.ledger import Approval
from redmen_ops.watch.assemble import safe_text
from redmen_ops.watch.events import is_real_technician, stops_of

if TYPE_CHECKING:
    from redmen_ops.deps import Deps


class JobState(StrEnum):
    NOT_SCHEDULED = "not_scheduled"
    BOOKED = "booked"
    WAITING_FOR_CLIENT = "waiting_for_client"
    APPROVED = "approved"
    DECLINED = "declined"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"


STATE_WORDS = {
    JobState.NOT_SCHEDULED: "Waiting for a technician",
    JobState.BOOKED: "Booked",
    JobState.WAITING_FOR_CLIENT: "Waiting for the client",
    JobState.APPROVED: "Approved",
    JobState.DECLINED: "Declined by the client",
    JobState.IN_PROGRESS: "Under way",
    JobState.COMPLETED: "Visit completed",
}
# The order of the board: what is happening now first, what is finished last.
BOARD_ORDER = (
    JobState.IN_PROGRESS,
    JobState.APPROVED,
    JobState.WAITING_FOR_CLIENT,
    JobState.BOOKED,
    JobState.NOT_SCHEDULED,
    JobState.COMPLETED,
    JobState.DECLINED,
)
_APPROVAL_STATES = {
    "waiting": JobState.WAITING_FOR_CLIENT,
    "approved": JobState.APPROVED,
    "declined": JobState.DECLINED,
}
URGENT_LINE = "Urgent job: no approval needed"
_STEP_WORDS = {"Travelling": "set off", "Onsite": "arrived", "Completed": "marked it completed"}


@dataclass(frozen=True)
class JobVisit:
    visit_id: int
    technician: str
    day: date


@dataclass(frozen=True)
class JobLine:
    job_id: int
    name: str
    site_name: str
    issued: date | None
    due: date | None
    state: JobState
    where: str
    visits: tuple[JobVisit, ...]


def _current(visits: list[Schedule], today: date) -> Schedule:
    todays = [v for v in visits if v.date == today]
    if todays:
        return todays[0]
    ahead = [v for v in visits if v.date > today]
    return ahead[0] if ahead else visits[-1]


def _where(
    visit: Schedule,
    statuses: list[MobileStatusLog],
    today: date,
    approval: Approval | None = None,
    urgent: bool = False,
    stops: Sequence[MobileStatusLog] = (),
) -> tuple[JobState, str]:
    technician = safe_text(visit.staff.name)
    if visit.date > today:
        booked = f"{technician} is booked for {format_day(visit.date)}"
        if approval is None:  # no notice drafted yet
            return JobState.BOOKED, booked
        if approval == "approved" and urgent:
            return JobState.APPROVED, f"{booked}. {URGENT_LINE}"
        return _APPROVAL_STATES[approval], booked
    mine = sorted((s for s in statuses if status_belongs_to(s, visit)), key=lambda s: (s.date_logged, s.id))
    on_day = "today" if visit.date == today else f"on {format_day(visit.date)}"
    if not mine:
        if visit.date == today:
            return JobState.BOOKED, f"{technician} is booked for today"
        return JobState.IN_PROGRESS, f"{technician} was booked {on_day}; no status was recorded"
    latest = mine[-1]
    left = next((s for s in stops if s.date_logged > latest.date_logged), None)
    if left is not None:  # set off, then left for another job: nobody is on the way
        set_off, gone = hhmm(latest.date_logged), hhmm(left.date_logged)
        return JobState.BOOKED, f"{technician} set off at {set_off} but left for another job at {gone}"
    step = _STEP_WORDS.get(latest.status_name, latest.status_name.lower())
    state = JobState.COMPLETED if latest.status_name == "Completed" else JobState.IN_PROGRESS
    when = f"at {hhmm(latest.date_logged)}" if visit.date == today else on_day
    return state, f"{technician} {step} {when}"


def _line(
    job: Job,
    visits: list[Schedule],
    statuses: list[MobileStatusLog],
    today: date,
    approval: Approval | None = None,
    urgent: bool = False,
    stops: Sequence[MobileStatusLog] = (),
) -> JobLine:
    if visits:
        current = _current(visits, today)
        state, where = _where(current, statuses, today, approval, urgent, stops)
        later = next((v for v in visits if v.date > max(today, current.date)), None)
        if later is not None:
            where += f". Next visit: {format_day(later.date)}"
    else:
        state, where = JobState.NOT_SCHEDULED, "No technician booked yet"
    return JobLine(
        job_id=job.id,
        name=safe_text(job.name),
        site_name=safe_text(job.site.name),
        issued=job.date_issued,
        due=job.due_date,
        state=state,
        where=where,
        visits=tuple(JobVisit(v.id, safe_text(v.staff.name), v.date) for v in visits),
    )


async def job_lines(deps: Deps) -> list[JobLine]:
    """One line per job Redmen Ops can see, in job-number order."""
    today = deps.clock.now().astimezone(SYDNEY).date()
    back = today - timedelta(days=deps.rules.jobs_days_back)
    ahead = today + timedelta(days=deps.rules.watch_days_ahead)
    by_job: dict[int, list[Schedule]] = {}
    for schedule in await deps.simpro.list_schedules(back, ahead):
        if schedule.type == "job" and is_real_technician(schedule.staff):
            by_job.setdefault(schedule.job_id, []).append(schedule)
    statuses = await deps.simpro.list_mobile_status(datetime.combine(back, time.min, tzinfo=SYDNEY))
    now = deps.clock.now()
    limit = timedelta(minutes=deps.rules.no_arrival_minutes)
    statuses_today = [s for s in statuses if s.date_logged.astimezone(SYDNEY).date() == today]
    lines = []
    for job in await deps.simpro.list_jobs():
        visits = sorted(by_job.get(job.id, []), key=lambda s: (s.date, s.id))
        # the approval belongs to the visit the line follows
        current = _current(visits, today) if visits else None
        approval = deps.ledger.get_approval(current.id) if current is not None else None
        stops: list[MobileStatusLog] = []
        if current is not None and current.date == today:
            mine = [s for s in statuses_today if status_belongs_to(s, current)]
            stops = stops_of(mine, statuses_today, now, limit)
        lines.append(_line(job, visits, statuses, today, approval, deps.rules.is_urgent(job), stops))
    return lines


async def job_line(job_id: int, deps: Deps) -> JobLine | None:
    return next((line for line in await job_lines(deps) if line.job_id == job_id), None)


def in_board_order(lines: list[JobLine]) -> list[JobLine]:
    return sorted(lines, key=lambda line: (BOARD_ORDER.index(line.state), line.job_id))
