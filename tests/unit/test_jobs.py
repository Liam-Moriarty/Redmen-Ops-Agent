from datetime import date

from helpers import deps_at

from redmen_ops.watch.jobs import (
    BOARD_ORDER,
    STATE_WORDS,
    JobState,
    _where,
    in_board_order,
    job_line,
    job_lines,
)

WAITING = [20426, 20427, 20428]


async def test_every_job_has_one_line_in_job_number_order() -> None:
    lines = await job_lines(deps_at("07:00"))
    assert [line.job_id for line in lines] == list(range(20417, 20431))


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


async def _state_with(approval: str | None, job_id: int = 20429, sid: int = 48223):
    deps = deps_at("07:00")
    if approval is not None:
        deps.ledger.set_approval(sid, approval, "Jane Doe")  # type: ignore[arg-type]
    line = await job_line(job_id, deps)
    assert line is not None
    return line


async def test_a_future_visit_with_no_notice_drafted_stays_booked() -> None:
    assert (await _state_with(None)).state is JobState.BOOKED


async def test_a_future_visit_takes_its_state_from_the_clients_approval() -> None:
    expected = {
        "waiting": (JobState.WAITING_FOR_CLIENT, "Waiting for the client"),
        "approved": (JobState.APPROVED, "Approved"),
        "declined": (JobState.DECLINED, "Declined by the client"),
    }
    for approval, (state, words) in expected.items():
        line = await _state_with(approval)
        assert line.state is state and STATE_WORDS[state] == words
        assert line.where.startswith("Grace Tolliver is booked for ")


async def test_an_urgent_visit_approved_by_the_urgent_rule_says_no_approval_is_needed() -> None:
    deps = deps_at("07:00")
    assert deps.rules.is_urgent(await _job(deps, 20422))
    ahead = await deps.simpro.get_schedule(48219)  # Wednesday 30 December, a call-out
    assert ahead is not None
    state, where = _where(ahead, [], date(2026, 12, 28), "approved", True)
    assert state is JobState.APPROVED and where.endswith("Urgent job: no approval needed")


async def _job(deps, job_id: int):  # type: ignore[no-untyped-def]
    return next(j for j in await deps.simpro.list_jobs() if j.id == job_id)


async def test_work_under_way_keeps_its_status_whatever_the_approval() -> None:
    deps = deps_at("16:00")
    deps.ledger.set_approval(48213, "declined", "Jane Doe")
    line = await job_line(20417, deps)
    assert line is not None and line.state is JobState.COMPLETED


def test_the_board_order_puts_approval_states_where_the_brief_says() -> None:
    assert [s.value for s in BOARD_ORDER] == [
        "in_progress",
        "approved",
        "waiting_for_client",
        "booked",
        "not_scheduled",
        "completed",
        "declined",
    ]


async def test_a_job_whose_technician_left_for_another_job_is_not_under_way() -> None:
    line = await job_line(20418, deps_at("10:30"))
    assert line is not None and line.state is JobState.BOOKED
    assert line.where == "Mei Lin Chau set off at 07:50 but left for another job at 08:55"
    later = await job_line(20418, deps_at("16:00"))
    assert later is not None and later.state is JobState.COMPLETED
