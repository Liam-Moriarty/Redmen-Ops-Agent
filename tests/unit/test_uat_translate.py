"""The Simpro UAT server's records, turned into the models the crews use. Made-up records only."""

from datetime import date, datetime

from helpers_uat import JOBS, SCHEDULES, SITES, TIMELINES

from redmen_ops.clock import SYDNEY
from redmen_ops.domain.simpro_models import status_belongs_to
from redmen_ops.gateways.uat_translate import (
    job_of,
    schedule_of,
    signatures_of,
    site_of,
    statuses_of,
    work_order_of,
)

LIAM = {"id": 1725, "name": "Liam Kerr"}
PRIYA = {"id": 1731, "name": "Priya Shah"}


def sched(sid: int):
    return schedule_of(next(s for s in SCHEDULES if s["id"] == sid))


SCHEDULE_1725 = sched(408846)  # job 417525, 16:00 to 16:15
SHARED_1725, SHARED_1731 = sched(408860), sched(408861)  # job 417527, two technicians


def E(kind: str, message: str, hhmm: str, staff=LIAM, day: str = "2024-11-20") -> dict:
    return {"type": kind, "message": message, "staff": staff, "date": f"{day}T{hhmm}:00+11:00"}


def test_a_schedule_keeps_its_ids_day_and_blocks():
    s = schedule_of(
        {
            "id": 408846,
            "type": "job",
            "reference": "417525-251932",
            "job_id": 417525,
            "staff": {"id": 1725, "name": "Liam Kerr"},
            "date": "2024-11-20",
            "total_hours": 0.25,
            "blocks": [
                {"start": "2024-11-20T16:00:00+11:00", "end": "2024-11-20T16:15:00+11:00", "hours": 0.25}
            ],
        }
    )
    assert (s.id, s.type, s.job_id, s.cost_center_id, s.staff.id, s.date) == (
        408846,
        "job",
        417525,
        251932,
        1725,
        date(2024, 11, 20),
    )
    assert (s.blocks[0].start_time, s.blocks[0].end_time, s.blocks[0].hrs) == ("16:00", "16:15", 0.25)
    assert s.staff.type == "employee"  # the server gives no type; a booked person counts as an employee
    assert s.blocks[0].iso_start == datetime(2024, 11, 20, 16, 0, tzinfo=SYDNEY)
    assert s.date_modified == datetime(2024, 11, 20, 0, 0, tzinfo=SYDNEY)


def test_a_job_holds_no_contact_no_money_and_no_internal_notes():
    j = job_of(JOBS[417525])  # its description holds an email and a phone number, its notes another phone
    assert (j.site_contact, j.customer_contact, j.tags) == (None, None, [])
    dumped = j.model_dump_json()
    for gone in (
        "@",
        "0412",
        "jo@example.com",
        "0499",
        "slow to pay",
        "1234.5",
        "PO-1",
        "Dana",
        "Harbourside",
    ):
        assert gone not in dumped
    assert (j.id, j.site.id, j.date_issued, j.stage) == (417525, 9101, date(2024, 11, 1), "Progress")
    assert "Monthly test" in j.description and "Call Jo" in j.description


def test_a_site_keeps_its_name_and_public_notes_only():
    s = site_of(SITES[9101])
    assert (s.id, s.name) == (9101, "Site 9101")
    assert "Key at reception" in s.public_notes and "0400" not in s.public_notes
    assert "Made Up Street" not in s.model_dump_json()
    assert site_of(SITES[9102]).public_notes == ""


def test_two_statuses_in_one_entry_become_two_records():
    ev = [
        {
            "type": "Mobile Status",
            "message": "Mobile status set to Completed (15:58) Mobile status set to Onsite (15:51)",
            "staff": LIAM,
            "date": "2024-11-20T15:58:32+11:00",
        }
    ]
    got = statuses_of(ev, [SCHEDULE_1725])
    assert [
        (s.status_name, s.date_logged.strftime("%H:%M")) for s in sorted(got, key=lambda s: s.date_logged)
    ] == [
        ("Onsite", "15:51"),
        ("Completed", "15:58"),
    ]
    assert {s.work_order.id for s in got} == {SCHEDULE_1725.id} and len({s.id for s in got}) == 2
    assert all(s.date_synced == datetime(2024, 11, 20, 15, 58, 32, tzinfo=SYDNEY) for s in got)
    assert all(status_belongs_to(s, SCHEDULE_1725) for s in got)


def test_the_same_press_always_gets_the_same_id():
    events, schedules = TIMELINES[417527], [SHARED_1725, SHARED_1731]
    first, again = statuses_of(events, schedules), statuses_of(list(reversed(events)), schedules)
    assert {(s.id, s.status_name, s.date_logged) for s in first} == {
        (s.id, s.status_name, s.date_logged) for s in again
    }
    assert len({s.id for s in first}) == len(first) == 3


def test_each_technician_on_a_shared_job_gets_only_their_own():
    events = TIMELINES[417527]
    assert {s.staff.id for s in statuses_of(events, [SHARED_1725])} == {1725}
    assert {s.staff.id for s in statuses_of(events, [SHARED_1731])} == {1731}
    a, b = work_order_of(events, SHARED_1725), work_order_of(events, SHARED_1731)
    assert a is not None and b is not None
    assert (a.description_notes, b.description_notes) == (
        "Panel reset, fault cleared.",
        "Checked the detectors on level 2.",
    )
    assert signatures_of(events, SHARED_1731) is None  # only 1725 signed
    signed = signatures_of(events, SHARED_1725)
    assert signed is not None and signed[0].technician == "captured" and signed[0].client == ""


def test_an_unknown_status_passes_and_a_status_on_another_day_is_dropped():
    ev = [
        E("Mobile Status", "Mobile status set to End Of Day (17:02)", "17:02"),
        E("Mobile Status", "Mobile status set to Follow Up Required (17:05)", "17:05"),
        E("Mobile Status", "Mobile status set to Onsite (09:00)", "09:00", day="2024-11-22"),
        E("Mobile Status", "Mobile status set to Onsite (09:00)", "09:00", staff=PRIYA),
    ]
    assert [s.status_name for s in statuses_of(ev, [SCHEDULE_1725])] == ["End Of Day", "Follow Up Required"]


def test_the_work_note_is_escaped_and_ordered():
    wo = work_order_of(
        [
            E("Work Order Technician Notes", "<b>Panel</b> ok, ring 0412 345 678", "15:55"),
            E("Work Order Description", "Monthly test", "15:40"),
        ],
        SCHEDULE_1725,
    )
    assert wo is not None and wo.id == SCHEDULE_1725.id
    assert wo.description_notes.startswith("Monthly test\n\n&lt;b&gt;Panel&lt;/b&gt; ok")
    assert "0412" not in wo.description_notes
    assert wo.date_modified.strftime("%H:%M") == "15:55" and wo.description_notes_customer_visible is False
    assert (wo.staff.id, wo.work_order_date) == (1725, date(2024, 11, 20))


def test_a_work_order_with_statuses_only_has_an_empty_note():
    wo = work_order_of([E("Mobile Status", "Mobile status set to Onsite (15:51)", "15:51")], SCHEDULE_1725)
    assert wo is not None and wo.description_notes == "" and wo.date_modified.strftime("%H:%M") == "15:51"
    assert work_order_of([E("General Message", "hello", "15:00")], SCHEDULE_1725) is None


def test_a_message_that_is_not_a_status_gives_nothing():
    assert (
        statuses_of(
            [
                E("Mobile Status", "", "15:00"),
                E("Mobile Status", "Mobile status set to (aa:bb)", "15:00"),
                E("Mobile Status", "Mobile status set to Onsite (25:70)", "15:00"),
                E("General Message", "Mobile status set to Onsite (09:00)", "15:00"),
            ],
            [SCHEDULE_1725],
        )
        == []
    )
