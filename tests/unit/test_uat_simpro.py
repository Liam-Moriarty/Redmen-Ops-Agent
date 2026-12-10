"""The Simpro UAT reader replays a past day: only the kept visits, each showing what had happened by "now"."""

from datetime import date, datetime

import pytest
from helpers import FixedClock
from helpers_uat import KEY, URL, FakeMcp, uat_answers
from pydantic import SecretStr

from redmen_ops.clock import SYDNEY
from redmen_ops.gateways.mcp_client import ALLOWED_TOOLS, McpError, McpReader
from redmen_ops.gateways.uat_simpro import UatForms, UatSimpro

REPLAY = date(2024, 11, 20)
SINCE = datetime(2024, 11, 20, tzinfo=SYDNEY)


def reader(hhmm: str, max_visits: int = 10, day: date = REPLAY) -> tuple[UatSimpro, FakeMcp]:
    fake = FakeMcp(uat_answers)
    mcp = McpReader(URL, SecretStr(KEY), 1, transport=fake)
    return UatSimpro(mcp, FixedClock(day, hhmm), REPLAY, max_visits), fake


async def test_job_visits_only_and_the_first_of_each_day_are_kept():
    r, _ = reader("07:00", max_visits=2)
    got = await r.list_schedules(REPLAY, REPLAY)
    assert [s.id for s in got] == [408850, 408860]  # 08:00, then the first 10:00 visit by id
    assert all(s.type == "job" for s in got)
    assert await r.get_schedule(408861) is None and await r.get_schedule(408846) is None
    assert await r.get_schedule(408870) is None  # an activity, not a visit
    r, _ = reader("07:00")
    assert [s.id for s in await r.list_schedules(REPLAY, REPLAY)] == [408846, 408850, 408860, 408861, 408880]
    assert [s.id for s in await r.list_schedules(date(2024, 11, 21), date(2024, 11, 21))] == [408890]


async def test_days_outside_the_replay_window_are_not_asked_for():
    r, fake = reader("07:00")
    assert await r.list_schedules(date(2026, 12, 1), date(2026, 12, 20)) == []
    assert await r.list_schedules(date(2024, 10, 1), date(2024, 11, 18)) == []
    assert fake.requests == []


async def test_the_window_is_read_once():
    r, fake = reader("07:00")
    for _ in range(3):
        await r.list_schedules(REPLAY, REPLAY)
        await r.get_schedule(408846)
    assert fake.count("simprouat_list_schedules") == 1
    (_, arguments) = fake.calls[0]
    assert (arguments["date_from"], arguments["date_to"]) == ("2024-11-19", "2024-12-04")


async def test_nothing_has_happened_at_seven():
    r, _ = reader("07:00")
    assert await r.list_mobile_status(SINCE) == []
    assert await r.get_work_order(await r.get_schedule(408846)) is None
    assert await r.get_signatures(408846) is None


async def test_the_day_unfolds_with_the_clock():
    r, _ = reader("15:52")
    assert [s.status_name for s in await r.list_mobile_status(SINCE) if s.work_order.id == 408846] == [
        "Onsite"
    ]
    wo = await r.get_work_order(await r.get_schedule(408846))
    assert wo is not None and wo.description_notes == "" and await r.get_signatures(wo.id) is None
    r, _ = reader("16:30")
    wo = await r.get_work_order(await r.get_schedule(408846))
    assert wo is not None and wo.description_notes.startswith("Monthly test of the fire panel")
    signed = await r.get_signatures(wo.id)
    assert signed is not None and signed.technician == "captured" and signed.client == ""
    names = [s.status_name for s in await r.list_mobile_status(SINCE) if s.work_order.id == 408846]
    assert names == ["Onsite", "Completed"]
    r, _ = reader("20:00")
    names = [s.status_name for s in await r.list_mobile_status(SINCE) if s.work_order.id == 408846]
    assert names == ["Onsite", "Completed", "End Of Day"]  # an unknown status passes through as a record


async def test_since_limits_the_statuses():
    r, _ = reader("20:00")
    later = await r.list_mobile_status(datetime(2024, 11, 20, 12, 0, tzinfo=SYDNEY))
    assert later and all(s.date_synced >= datetime(2024, 11, 20, 12, 0, tzinfo=SYDNEY) for s in later)


async def test_jobs_are_listed_once_issued():
    r, _ = reader("07:00")
    assert [j.id for j in await r.list_jobs()] == [
        417525,
        417526,
        417527,
        417529,
    ]  # 417530 is issued tomorrow
    r, _ = reader("07:00", day=date(2024, 11, 21))
    assert 417530 in [j.id for j in await r.list_jobs()]


async def test_a_future_visit_reads_no_timeline():
    r, fake = reader("20:00")
    assert await r.get_work_order(await r.get_schedule(408890)) is None
    assert await r.get_signatures(408890) is None
    await r.list_mobile_status(SINCE)
    asked = {a["job_id"] for t, a in fake.calls if t == "simprouat_get_job_timeline"}
    assert 417530 not in asked


async def test_each_job_is_fetched_once_and_a_failure_is_tried_again():
    r, fake = reader("16:30")
    for _ in range(3):
        await r.list_mobile_status(SINCE)
    assert fake.count("simprouat_get_job_timeline") == 4  # the four jobs with visits today
    fake.fail_next("simprouat_get_job")
    with pytest.raises(McpError):
        await r.get_job(417525)
    assert (await r.get_job(417525)).id == 417525
    assert (await r.get_job(417525)).id == 417525
    assert fake.count("simprouat_get_job") == 2  # the failed one, then one kept


async def test_a_site_has_its_public_notes_without_contact_details():
    r, _ = reader("07:00")
    site = await r.get_site(9101)
    assert site is not None and "Key at reception" in site.public_notes and "0400" not in site.public_notes


async def test_only_the_four_tools_are_ever_called():
    r, fake = reader("16:30")
    for schedule in await r.list_schedules(REPLAY, date(2024, 11, 21)):
        await r.get_work_order(schedule)
        await r.get_signatures(schedule.id)
        job = await r.get_job(schedule.job_id)
        assert job is not None
        await r.get_site(job.site.id)
    await r.list_jobs()
    await r.list_mobile_status(SINCE)
    await r.list_attachments(408846)
    await r.list_activity_schedules(1725, REPLAY)
    await r.list_employees()
    assert fake.tools_called() <= ALLOWED_TOOLS


async def test_no_forms_no_photos_no_leave_and_no_employees():
    r, fake = reader("16:30")
    assert await UatForms().get_test_form(417525, REPLAY) is None
    assert await r.list_attachments(408846) == []
    assert await r.list_activity_schedules(1725, REPLAY) == []
    assert await r.list_employees() == []
    assert fake.requests == []


async def test_a_shared_job_keeps_each_technicians_own_progress():
    r, _ = reader("20:00")
    liam = await r.get_work_order(await r.get_schedule(408860))
    priya = await r.get_work_order(await r.get_schedule(408861))
    assert liam is not None and priya is not None
    assert liam.description_notes != priya.description_notes
    assert await r.get_signatures(408861) is None
    statuses = await r.list_mobile_status(SINCE)
    assert {s.staff.id for s in statuses if s.work_order.id == 408861} == {1731}
