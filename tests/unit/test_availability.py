from dataclasses import replace
from datetime import date, datetime, time, timedelta
from typing import Any

from helpers import deps_at

from redmen_ops.clock import SYDNEY
from redmen_ops.domain.simpro_models import ActivitySchedule, Employee, Job, Schedule
from redmen_ops.domain.whiteboard_models import Licence, Qualifications
from redmen_ops.watch.availability import Candidate, Proposal, first_day, propose, qualifies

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


def job(due: date | None = date(2027, 1, 15), name: str = "Repair x") -> Job:
    return Job.model_validate({"ID": 30000, "Name": name, "Site": {"ID": 1, "Name": "y"}, "DueDate": due})


async def proposal_with(
    simpro: Any, the_job: Job | None = None, today: date = MONDAY, whiteboard: Any = None, **kw: Any
) -> Proposal:
    deps = replace(deps_at("07:00"), simpro=simpro, whiteboard=whiteboard or FakeWhiteboard(None))
    return await propose(the_job or job(), today, deps, **kw)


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
    assert got == Proposal(30000, None, (), required=("Portable repairs",))


async def test_a_due_date_today_or_past_gives_no_day() -> None:
    for due in (MONDAY, MONDAY - timedelta(days=3)):
        assert await proposal_with(FakeSimpro(TEAM), job(due)) == Proposal(
            30000, None, (), required=("Portable repairs",)
        )


async def test_nobody_free_gives_no_day() -> None:
    away = away_on([MONDAY + timedelta(days=d) for d in (1, 2, 3)])
    got = await proposal_with(FakeSimpro(TEAM, absences=away), job(date(2026, 12, 31)))
    assert got == Proposal(30000, None, (), required=("Portable repairs",))


async def test_the_schedules_are_read_once_for_the_whole_range() -> None:
    simpro = FakeSimpro(TEAM)
    await proposal_with(simpro)
    assert simpro.schedule_reads == 1


async def test_the_made_up_job_20426_skips_daniel_and_owen_on_the_29th() -> None:
    deps = deps_at("07:00")
    the_job = await deps.simpro.get_job(20426)
    assert the_job is not None
    got = await propose(the_job, MONDAY, deps, asked_for=date(2026, 12, 29))
    assert got.day == date(2026, 12, 29)
    ids = [c.staff_id for c in got.candidates]
    assert 27 not in ids and 29 not in ids and 12 not in ids
    assert [c.name for c in got.candidates] == ["Hannah Doyle", "Liam Kerr", "Mei Lin Chau"]


class FakeWhiteboard:
    def __init__(self, rows: list[Qualifications] | None) -> None:
        self.rows = rows

    async def list_qualifications(self) -> list[Qualifications] | None:
        return self.rows


def row(staff_id: int, skills: list[str], licences: tuple[Licence, ...] = ()) -> Qualifications:
    return Qualifications(staff_id=staff_id, skills={s: True for s in skills}, licences=licences)


SPRINKLER = "Monthly testing: pumps / sprinklers"
SPRINKLER_JOB = job(date(2027, 3, 1), "Sprinkler monthly test")


async def test_only_qualified_technicians_are_proposed() -> None:
    rows = [row(1, [SPRINKLER]), row(2, ["Portable repairs"]), row(3, [SPRINKLER])]  # 4 has no row
    got = await proposal_with(FakeSimpro(TEAM), SPRINKLER_JOB, whiteboard=FakeWhiteboard(rows))
    assert [c.staff_id for c in got.candidates] == [1, 3]
    assert got.qualifications_checked and not got.nobody_qualifies and got.required == (SPRINKLER,)


async def test_the_made_up_list_leaves_out_29_and_32_for_a_sprinkler_job() -> None:
    deps = deps_at("07:00")
    got = await propose(SPRINKLER_JOB, MONDAY, deps)
    assert got.qualifications_checked and got.day is not None
    assert not {29, 32, 34} & {c.staff_id for c in got.candidates}


async def test_nobody_qualifies_tries_no_day() -> None:
    simpro = FakeSimpro(TEAM)
    got = await proposal_with(
        simpro, SPRINKLER_JOB, whiteboard=FakeWhiteboard([row(1, ["Portable repairs"])])
    )
    assert got.nobody_qualifies and got.day is None and got.candidates == ()
    assert simpro.schedule_reads == 0


async def test_a_licence_expiring_mid_search_counts_per_day() -> None:
    licence_job = job(date(2027, 3, 1), "Sprinkler monthly test")
    expiring = Licence(name="Backflow", expires=date(2027, 1, 12))
    team = [employee(1, "Ann Bell"), employee(2, "Cal Dunn")]
    wb = FakeWhiteboard([row(1, [SPRINKLER], (expiring,)), row(2, [SPRINKLER], (Licence(name="Backflow"),))])
    deps_rules = replace(deps_at("07:00").rules)
    kinds = dict(deps_rules.job_kinds)
    kinds["sprinkler_test"] = replace(kinds["sprinkler_test"], licences=("Backflow",))
    deps = replace(
        deps_at("07:00"), simpro=FakeSimpro(team), whiteboard=wb, rules=replace(deps_rules, job_kinds=kinds)
    )
    early = await propose(licence_job, MONDAY, deps, asked_for=date(2027, 1, 12))
    late = await propose(licence_job, MONDAY, deps, asked_for=date(2027, 1, 13))
    assert [c.staff_id for c in early.candidates] == [1, 2]
    assert [c.staff_id for c in late.candidates] == [2]
    assert qualifies(row(1, [SPRINKLER], (expiring,)), (SPRINKLER,), ("Backflow",), date(2027, 1, 12))
    assert not qualifies(row(1, [SPRINKLER], (expiring,)), (SPRINKLER,), ("Backflow",), date(2027, 1, 13))


async def test_search_starts_two_weeks_ahead() -> None:
    got = await proposal_with(FakeSimpro(TEAM), job(None, "Sprinkler monthly test"))
    assert got.day == MONDAY + timedelta(days=14)


async def test_the_two_week_start_skips_a_weekend() -> None:
    rules = deps_at("07:00").rules
    assert first_day(job(None, "General visit"), date(2026, 12, 26), rules) == date(
        2027, 1, 11
    )  # day 14 is Sat 9th


async def test_urgent_search_starts_tomorrow() -> None:
    got = await proposal_with(FakeSimpro(TEAM), job(None, "Sprinkler fault call-out"))
    assert got.day == MONDAY + timedelta(days=1)


async def test_close_due_date_starts_tomorrow() -> None:
    got = await proposal_with(FakeSimpro(TEAM), job(MONDAY + timedelta(days=5), "Sprinkler monthly test"))
    assert got.day == MONDAY + timedelta(days=1)


async def test_asked_for_date_is_the_first_day() -> None:
    asked = date(2027, 1, 20)
    got = await proposal_with(FakeSimpro(TEAM), job(None, "Sprinkler monthly test"), asked_for=asked)
    assert got.day == asked


async def test_no_whiteboard_falls_back_to_availability() -> None:
    got = await proposal_with(FakeSimpro(TEAM), SPRINKLER_JOB, whiteboard=FakeWhiteboard(None))
    assert len(got.candidates) == 3 and got.day is not None
    assert not got.qualifications_checked and not got.nobody_qualifies


async def test_gear_not_checked_does_not_block() -> None:
    got = await proposal_with(FakeSimpro(TEAM))
    assert got.day == MONDAY + timedelta(days=1) and not got.gear_checked


async def test_a_gear_check_returning_false_moves_to_the_next_day() -> None:
    first = MONDAY + timedelta(days=1)
    got = await proposal_with(FakeSimpro(TEAM), gear=lambda j, d: d != first)
    assert got.day == first + timedelta(days=1) and got.gear_checked


def test_shifted_start_past_due_date_falls_back_to_tomorrow() -> None:
    rules = deps_at("07:00").rules
    today = date(2026, 12, 26)  # day 14 is Sat 9 Jan, shifted to Mon 11 Jan; the job is due Sun 10 Jan
    assert first_day(job(date(2027, 1, 10), "General visit"), today, rules) == date(2026, 12, 27)


def test_asked_for_date_in_the_past_starts_tomorrow() -> None:
    rules = deps_at("07:00").rules
    assert first_day(job(None, "General visit"), MONDAY, rules, asked_for=MONDAY - timedelta(days=3)) == date(
        2026, 12, 29
    )


# ---- final fix pass ----


async def test_a_date_asked_for_after_the_due_date_is_searched_from_that_date() -> None:
    asked = date(2027, 1, 20)  # the job is due Friday 15 January
    got = await proposal_with(
        FakeSimpro(TEAM), job(date(2027, 1, 15), "Sprinkler monthly test"), asked_for=asked
    )
    assert got.day == asked and got.after_due
    away = away_on([asked + timedelta(days=n) for n in range(0, 40)])
    none = await proposal_with(
        FakeSimpro(TEAM, absences=away), job(date(2027, 1, 15), "Sprinkler monthly test"), asked_for=asked
    )
    assert (
        none.day is None and none.after_due
    )  # searched from the date asked for, not stopped at the due date
    before = await proposal_with(
        FakeSimpro(TEAM), job(date(2027, 1, 15), "Sprinkler monthly test"), asked_for=date(2027, 1, 12)
    )
    assert before.day == date(2027, 1, 12) and not before.after_due


async def test_a_required_licence_nobody_holds_means_nobody_qualifies() -> None:
    rules = deps_at("07:00").rules
    kinds = dict(rules.job_kinds)
    kinds["sprinkler_test"] = replace(kinds["sprinkler_test"], licences=("Backflow",))
    expired = Licence(name="Backflow", expires=date(2026, 12, 1))  # ran out before the search starts
    simpro = FakeSimpro(TEAM)
    deps = replace(
        deps_at("07:00"),
        simpro=simpro,
        whiteboard=FakeWhiteboard([row(1, [SPRINKLER]), row(2, [SPRINKLER], (expired,))]),
        rules=replace(rules, job_kinds=kinds),
    )
    got = await propose(SPRINKLER_JOB, MONDAY, deps)
    assert got.nobody_qualifies and got.day is None and got.candidates == ()
    assert got.required == (SPRINKLER, "Backflow")
    assert simpro.schedule_reads == 0  # no day was tried
