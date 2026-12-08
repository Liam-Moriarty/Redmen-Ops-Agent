from datetime import date

from helpers import deps_at

from redmen_ops.watch.jobs import BOARD_ORDER, JobState, in_board_order, job_line, job_lines

WAITING = [20426, 20427, 20428]


async def test_every_job_has_one_line_in_job_number_order() -> None:
    lines = await job_lines(deps_at("07:00"))
    assert [line.job_id for line in lines] == list(range(20417, 20429))


async def test_a_job_with_no_technician_booked_is_not_scheduled() -> None:
    lines = await job_lines(deps_at("07:00"))
    waiting = [line for line in lines if line.state is JobState.NOT_SCHEDULED]
    assert [line.job_id for line in waiting] == WAITING
    assert all(line.where == "No technician booked yet" and line.visits == () for line in waiting)
    assert waiting[0].issued == date(2026, 12, 23) and waiting[0].due == date(2027, 1, 15)


async def test_a_job_follows_its_visit_through_the_day() -> None:
    early = await job_line(20417, deps_at("07:00"))
    assert early is not None and early.state is JobState.BOOKED
    assert early.where == "Daniel Reyes is booked for today"
    late = await job_line(20417, deps_at("16:00"))
    assert late is not None and late.state is JobState.COMPLETED
    assert late.where.startswith("Daniel Reyes marked it completed at ")
    assert [v.visit_id for v in late.visits] == [48213]


async def test_a_visit_ahead_is_booked_with_its_day() -> None:
    before = await job_line(20421, deps_at("07:00"))  # this visit is moved during the day
    assert before is not None and before.where == "Liam Kerr is booked for today"
    line = await job_line(20421, deps_at("16:00"))
    assert line is not None and line.state is JobState.BOOKED
    assert line.where == "Liam Kerr is booked for Monday 11 January 2027"


async def test_a_second_visit_ahead_is_named() -> None:
    line = await job_line(20422, deps_at("07:00"))
    assert line is not None and line.where.endswith("Next visit: Wednesday 30 December 2026")
    assert [v.visit_id for v in line.visits] == [48218, 48219]


async def test_a_job_issued_later_is_not_listed_yet() -> None:
    lines = await job_lines(deps_at("07:00", day=date(2026, 12, 28)))
    assert 20428 in [line.job_id for line in lines]
    deps = deps_at("07:00")
    jobs = await deps.simpro.list_jobs()
    assert all(job.date_issued is not None and job.date_issued <= date(2026, 12, 28) for job in jobs)


async def test_an_unknown_job_has_no_line() -> None:
    assert await job_line(99999, deps_at("07:00")) is None


async def test_the_board_order_puts_work_under_way_first() -> None:
    ordered = in_board_order(await job_lines(deps_at("10:30")))
    ranks = [BOARD_ORDER.index(line.state) for line in ordered]
    assert ranks == sorted(ranks)


async def test_no_line_holds_a_contact_detail() -> None:
    from redmen_ops.guardrails.redact import contains_email, contains_phone

    for line in await job_lines(deps_at("16:00")):
        text = f"{line.name} {line.site_name} {line.where}"
        assert not contains_email(text) and not contains_phone(text)
