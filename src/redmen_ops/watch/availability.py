"""Who could do a job, and on which day: the Scheduling crew's proposal.

A technician is any employee whose position holds the technician word (rules), not archived. Contractors are
not proposed: staff choose them by hand today.

Who may be proposed is settled in two steps. First the technicians qualified for the job kind: skills held,
from the Whiteboard list (a technician with no row is not qualified; no list at all falls back to availability
only). Then, day by day from the first suitable day: availability (no absence, booked hours below a full day),
licences valid that day, and the gear hook. Nothing here books anything: staff book it in Simpro.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta
from enum import StrEnum

from redmen_ops.deps import Deps
from redmen_ops.domain.simpro_models import Employee, Job, Schedule
from redmen_ops.domain.whiteboard_models import Qualifications
from redmen_ops.rules import Rules, SchedulingRules


class Unqualified(StrEnum):
    NOBODY = "nobody"


@dataclass(frozen=True)
class Candidate:
    staff_id: int
    name: str
    booked_hours: float


@dataclass(frozen=True)
class Proposal:
    job_id: int
    day: date | None  # None: nobody is free before the due date, or nobody is qualified
    candidates: tuple[Candidate, ...]
    qualifications_checked: bool = False  # False: there is no Whiteboard list, availability only
    gear_checked: bool = False  # False: no gear record exists, so gear decided nothing
    nobody_qualifies: bool = False  # nobody holds what the job needs; no day was tried
    required: tuple[str, ...] = ()  # the skills, then the licences, looked for
    after_due: bool = False  # the client asked for a date after the due date: searched from that date


@dataclass(frozen=True)
class DayLoad:
    booked_hours: float
    absent: bool


Check = Callable[[Employee, date, DayLoad, SchedulingRules], bool]
GearCheck = Callable[[Job, date], bool | None]


def is_available(staff: Employee, day: date, load: DayLoad, rules: SchedulingRules) -> bool:
    """Not away that day, and not already booked for a full day."""
    return not load.absent and load.booked_hours < rules.full_day_hours


# The checks run on each technician, in order, for each day.
CHECKS: tuple[Check, ...] = (is_available,)


def is_technician(staff: Employee, rules: SchedulingRules) -> bool:
    return not staff.archived and rules.technician_word.lower() in staff.position.lower()


def qualifies(q: Qualifications, skills: tuple[str, ...], licences: tuple[str, ...], day: date) -> bool:
    """Every skill held, and every licence held and not expired on the day."""
    expiry = {licence.name: licence.expires for licence in q.licences}

    def valid(name: str) -> bool:
        if name not in expiry:
            return False
        expires = expiry[name]
        return expires is None or expires >= day

    return all(q.skills.get(skill, False) for skill in skills) and all(valid(name) for name in licences)


def no_gear_record(job: Job, day: date) -> bool | None:
    """There is no gear record yet: not checked."""
    return None


def first_day(job: Job, today: date, rules: Rules, asked_for: date | None = None) -> date:
    """The search start, never before tomorrow: as asked, or tomorrow if urgent/soon, else 2 weeks on."""
    tomorrow = today + timedelta(days=1)
    if asked_for is not None:
        return max(asked_for, tomorrow)
    earliest = today + timedelta(days=rules.notice.window_min_days)
    if rules.is_urgent(job) or (job.due_date is not None and job.due_date < earliest):
        return tomorrow
    while earliest.weekday() not in rules.scheduling.working_days:
        earliest += timedelta(days=1)
    if job.due_date is not None and earliest > job.due_date:
        return tomorrow  # the weekend pushed the start past the due date
    return earliest


def candidate_days(
    job: Job, today: date, rules: SchedulingRules, start: date | None = None, *, after_due: bool = False
) -> list[date]:
    """Working days from `start` (default tomorrow) up to the due date, or `days_ahead_without_due` ahead.

    `after_due`: the client asked for a date after the due date, so the search runs
    `days_ahead_without_due` days from `start` instead of stopping at the due date."""
    if after_due and start is not None:
        last = start + timedelta(days=rules.days_ahead_without_due)
    else:
        last = job.due_date or today + timedelta(days=rules.days_ahead_without_due)
    days = []
    day = start or today + timedelta(days=1)
    while day <= last:
        if day.weekday() in rules.working_days:
            days.append(day)
        day += timedelta(days=1)
    return days


def _booked_hours(schedules: list[Schedule], staff_id: int, day: date) -> float:
    return sum(
        block.hrs
        for s in schedules
        if s.type == "job" and s.staff.id == staff_id and s.date == day
        for block in s.blocks
    )


async def propose(
    job: Job, today: date, deps: Deps, asked_for: date | None = None, gear: GearCheck = no_gear_record
) -> Proposal:
    rules = deps.rules.scheduling
    skills, licences = deps.rules.requirements_of(job)
    required = skills + licences
    start = first_day(job, today, deps.rules, asked_for)
    after_due = asked_for is not None and job.due_date is not None and start > job.due_date
    days = candidate_days(job, today, rules, start, after_due=after_due)
    technicians = [e for e in await deps.simpro.list_employees() if is_technician(e, rules)]
    rows = await deps.whiteboard.list_qualifications()
    checked = rows is not None
    by_staff = {q.staff_id: q for q in rows or []}
    if checked:  # settled once, before any day is tried: the skills, and every licence held and still
        # valid on the first day (a licence only runs out, so one not valid then is never valid later)
        technicians = [
            e for e in technicians if e.id in by_staff and qualifies(by_staff[e.id], skills, licences, start)
        ]
        if not technicians:
            return Proposal(
                job.id,
                None,
                (),
                qualifications_checked=True,
                nobody_qualifies=True,
                required=required,
                after_due=after_due,
            )
    if not days:
        return Proposal(
            job.id, None, (), qualifications_checked=checked, required=required, after_due=after_due
        )
    schedules = await deps.simpro.list_schedules(days[0], days[-1])  # read once for the whole range
    gear_checked = False
    for day in days:
        free: list[Candidate] = []
        for staff in technicians:
            if checked and not qualifies(by_staff[staff.id], skills, licences, day):
                continue  # a licence may run out part way through the search
            absent = bool(await deps.simpro.list_activity_schedules(staff.id, day))
            load = DayLoad(_booked_hours(schedules, staff.id, day), absent)
            if all(check(staff, day, load, rules) for check in CHECKS):
                free.append(Candidate(staff.id, staff.name, load.booked_hours))
        if not free:
            continue
        gear_ok = gear(job, day)
        gear_checked = gear_checked or gear_ok is not None
        if gear_ok is False:
            continue
        free.sort(key=lambda c: (c.booked_hours, c.name))
        return Proposal(
            job.id, day, tuple(free[: rules.propose_count]), checked, gear_checked, False, required, after_due
        )
    return Proposal(
        job.id,
        None,
        (),
        qualifications_checked=checked,
        gear_checked=gear_checked,
        required=required,
        after_due=after_due,
    )
