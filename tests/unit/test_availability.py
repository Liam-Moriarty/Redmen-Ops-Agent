from dataclasses import replace
from datetime import date, datetime, time, timedelta
from typing import Any

from helpers import deps_at

from redmen_ops.clock import SYDNEY
from redmen_ops.domain.simpro_models import ActivitySchedule, Employee, Job, Schedule
from redmen_ops.watch.availability import Candidate, Proposal, propose

MONDAY = date(2026, 12, 28)


def employee(staff_id: int, name: str, position: str = "Fire Technician", archived: bool = False) -> Employee:
    return Employee(id=staff_id, name=name, position=position, archived=archived)


def schedule(schedule_id: int, staff_id: int, name: str, day: date, hours: float) -> Schedule:
    start = datetime.combine(day, time(8, 0), tzinfo=SYDNEY)
    return Schedule.model_validate(
        {
            "ID": schedule_id,
            "Type": "job",
            "Reference": "30000-40000",
            "Staff": {"ID": staff_id, "Name": name, "Type": "employee"},
            "Date": day.isoformat(),
            "Blocks": [
                {
                    "StartTime": "08:00",
                    "EndTime": "16:00",
                    "ISO8601StartTime": start.isoformat(),
                    "ISO8601EndTime": (start + timedelta(hours=hours)).isoformat(),
                    "Hrs": hours,
                }
            ],
            "DateModified": start.isoformat(),
        }
    )


def absence(activity_id: int, staff_id: int, day: date, name: str = "Training") -> ActivitySchedule:
    return ActivitySchedule.model_validate(
        {
            "ID": activity_id,
            "Staff": {"ID": staff_id, "Name": "x", "Type": "employee"},
            "Date": day.isoformat(),
            "Activity": {"ID": 1, "Name": name},
        }
    )


class FakeSimpro:
    def __init__(
        self,
        employees: list[Employee],
        schedules: list[Schedule] = [],  # noqa: B006 - read only
        absences: list[ActivitySchedule] = [],  # noqa: B006 - read only
    ) -> None:
        self.employees = employees
        self.schedules = schedules
        self.absences = absences
        self.schedule_reads = 0

    async def list_employees(self) -> list[Employee]:
        return list(self.employees)

    async def list_schedules(self, date_from: date, date_to: date) -> list[Schedule]:
        self.schedule_reads += 1
        return [s for s in self.schedules if date_from <= s.date <= date_to]

    async def list_activity_schedules(self, staff_id: int, day: date) -> list[ActivitySchedule]:
        return [a for a in self.absences if a.staff.id == staff_id and a.date == day]


TEAM = [employee(1, "Ann Bell"), employee(2, "Cal Dunn"), employee(3, "Eve Fox"), employee(4, "Gus Hale")]


def job(due: date | None = date(2027, 1, 15)) -> Job:
    return Job.model_validate({"ID": 30000, "Name": "x", "Site": {"ID": 1, "Name": "y"}, "DueDate": due})


async def proposal_with(simpro: Any, the_job: Job | None = None, today: date = MONDAY) -> Proposal:
    deps = replace(deps_at("07:00"), simpro=simpro)
    return await propose(the_job or job(), today, deps)


async def test_the_earliest_working_day_with_someone_free_is_proposed() -> None:
    got = await proposal_with(FakeSimpro(TEAM))
    assert got.day == date(2026, 12, 29) and got.job_id == 30000


async def test_up_to_three_technicians_fewest_hours_first_then_by_name() -> None:
    day = date(2026, 12, 29)
    busy = [schedule(1, 1, "Ann Bell", day, 3.0), schedule(2, 4, "Gus Hale", day, 1.0)]
    got = await proposal_with(FakeSimpro(TEAM, busy))
    assert got.candidates == (
        Candidate(2, "Cal Dunn", 0.0),
        Candidate(3, "Eve Fox", 0.0),
        Candidate(4, "Gus Hale", 1.0),
    )


async def test_leave_or_any_absence_makes_a_technician_unavailable() -> None:
    day = date(2026, 12, 29)
    away = [absence(1, 2, day), absence(2, 3, day, "Annual Leave")]
    got = await proposal_with(FakeSimpro(TEAM, absences=away))
    assert [c.staff_id for c in got.candidates] == [1, 4]


async def test_a_full_day_makes_a_technician_unavailable() -> None:
    day = date(2026, 12, 29)
    full = [schedule(1, 1, "Ann Bell", day, 5.0), schedule(2, 1, "Ann Bell", day, 3.0)]
    got = await proposal_with(FakeSimpro(TEAM, full))
    assert 1 not in [c.staff_id for c in got.candidates]


async def test_only_employees_named_technicians_and_not_archived_are_proposed() -> None:
    staff = [
        employee(1, "Ann Bell", "Operations Support Administrator"),
        employee(2, "Cal Dunn", archived=True),
        employee(3, "Eve Fox", "fire technician"),
    ]
    got = await proposal_with(FakeSimpro(staff))
    assert [c.staff_id for c in got.candidates] == [3]


async def test_weekends_are_skipped() -> None:
    friday = date(2027, 1, 1)
    got = await proposal_with(FakeSimpro(TEAM), today=friday)
    assert got.day == date(2027, 1, 4)


def away_on(days: list[date]) -> list[ActivitySchedule]:
    """Every member of TEAM away on each of the days."""
    return [absence(n, member.id, d) for n, (member, d) in enumerate((m, d) for m in TEAM for d in days)]


async def test_no_due_date_looks_28_days_ahead() -> None:
    # free only on day 28 (Mon 25 Jan): proposed; free only on day 29 (Tue 26 Jan): past the look
    days = [MONDAY + timedelta(days=n) for n in range(1, 40)]
    day_28, day_29 = MONDAY + timedelta(days=28), MONDAY + timedelta(days=29)
    got = await proposal_with(FakeSimpro(TEAM, absences=away_on([d for d in days if d != day_28])), job(None))
    assert got.day == day_28
    got = await proposal_with(FakeSimpro(TEAM, absences=away_on([d for d in days if d != day_29])), job(None))
    assert got == Proposal(30000, None, ())


async def test_a_due_date_today_or_past_gives_no_day() -> None:
    for due in (MONDAY, MONDAY - timedelta(days=3)):
        assert await proposal_with(FakeSimpro(TEAM), job(due)) == Proposal(30000, None, ())


async def test_nobody_free_gives_no_day() -> None:
    away = away_on([MONDAY + timedelta(days=d) for d in (1, 2, 3)])
    got = await proposal_with(FakeSimpro(TEAM, absences=away), job(date(2026, 12, 31)))
    assert got == Proposal(30000, None, ())


async def test_the_schedules_are_read_once_for_the_whole_range() -> None:
    simpro = FakeSimpro(TEAM)
    await proposal_with(simpro)
    assert simpro.schedule_reads == 1


async def test_the_made_up_job_20426_skips_daniel_and_owen_on_the_29th() -> None:
    deps = deps_at("07:00")
    the_job = await deps.simpro.get_job(20426)
    assert the_job is not None
    got = await propose(the_job, MONDAY, deps)
    assert got.day == date(2026, 12, 29)
    ids = [c.staff_id for c in got.candidates]
    assert 27 not in ids and 29 not in ids and 12 not in ids
    assert [c.name for c in got.candidates] == ["Grace Tolliver", "Hannah Doyle", "Liam Kerr"]
