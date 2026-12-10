"""Who could do a job, and on which day: the Scheduling crew's proposal. Availability only, for now.

A technician is any employee whose position holds the technician word (rules), not archived. Contractors are
not proposed: staff choose them by hand today. Each technician is put through CHECKS for a day; the first
working day on which at least one passes every check wins.

Only availability is checked: no absence that day, and booked job hours below a full day. Skills, tools and
gear, and certificates and licences come later from a list kept by Redmen Ops (the OSA's Whiteboard
spreadsheet); each becomes one more check in CHECKS. Nothing here books anything: staff book it in Simpro.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta

from redmen_ops.deps import Deps
from redmen_ops.domain.simpro_models import Employee, Job, Schedule
from redmen_ops.rules import SchedulingRules


@dataclass(frozen=True)
class Candidate:
    staff_id: int
    name: str
    booked_hours: float


@dataclass(frozen=True)
class Proposal:
    job_id: int
    day: date | None  # None: nobody is free before the due date
    candidates: tuple[Candidate, ...]


@dataclass(frozen=True)
class DayLoad:
    booked_hours: float
    absent: bool


Check = Callable[[Employee, date, DayLoad, SchedulingRules], bool]


def is_available(staff: Employee, day: date, load: DayLoad, rules: SchedulingRules) -> bool:
    """Not away that day, and not already booked for a full day."""
    return not load.absent and load.booked_hours < rules.full_day_hours


# The checks run on each technician, in order. Skills, tools and gear, and certificates and licences are added
# here once the Whiteboard list exists.
CHECKS: tuple[Check, ...] = (is_available,)


def is_technician(staff: Employee, rules: SchedulingRules) -> bool:
    return not staff.archived and rules.technician_word.lower() in staff.position.lower()


def candidate_days(job: Job, today: date, rules: SchedulingRules) -> list[date]:
    """Working days from tomorrow up to the due date, or `days_ahead_without_due` ahead when there is none."""
    last = job.due_date or today + timedelta(days=rules.days_ahead_without_due)
    days = []
    day = today + timedelta(days=1)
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


async def propose(job: Job, today: date, deps: Deps) -> Proposal:
    rules = deps.rules.scheduling
    days = candidate_days(job, today, rules)
    if not days:
        return Proposal(job.id, None, ())
    technicians = [e for e in await deps.simpro.list_employees() if is_technician(e, rules)]
    schedules = await deps.simpro.list_schedules(days[0], days[-1])  # read once for the whole range
    for day in days:
        free: list[Candidate] = []
        for staff in technicians:
            absent = bool(await deps.simpro.list_activity_schedules(staff.id, day))
            load = DayLoad(_booked_hours(schedules, staff.id, day), absent)
            if all(check(staff, day, load, rules) for check in CHECKS):
                free.append(Candidate(staff.id, staff.name, load.booked_hours))
        if free:
            free.sort(key=lambda c: (c.booked_hours, c.name))
            return Proposal(job.id, day, tuple(free[: rules.propose_count]))
    return Proposal(job.id, None, ())
