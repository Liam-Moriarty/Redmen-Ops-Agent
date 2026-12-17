import dataclasses
import json
import re
from collections.abc import Iterator
from datetime import date
from typing import Any

import pytest
from helpers import BASE_DAY, deps_at, hub_collection

from redmen_ops.captain import tools
from redmen_ops.captain.tools import (
    ask_crew,
    get_job,
    get_visit,
    list_jobs,
    list_visits,
    list_waiting_drafts,
    show_jobs_card,
    technician_day,
)
from redmen_ops.deps import Deps, set_deps
from redmen_ops.domain.job_ref import JobRef
from redmen_ops.domain.visit import Visit
from redmen_ops.guardrails.redact import contains_email, contains_phone
from redmen_ops.watch.assemble import assemble_visit

ASK_ERROR = (
    'I can only ask for a visit notice, an "on the way" email, a "no longer on the way" email, '
    "a test sheet email, a service report or the notes from site, for a visit I can see."
)
DAY_ERROR = "I can read 'today', 'tomorrow' or a date like 2026-12-28."
ALL_IDS = [48213, 48214, 48215, 48216, 48217, 48218, 48219, 48220, 48221, 48222, 48223, 48224]


@pytest.fixture(autouse=True)
def _deps() -> Iterator[None]:
    set_deps(deps_at("16:00"))
    yield
    set_deps(None)


def _no_contact_details(value: object) -> None:
    text = json.dumps(value)
    assert not contains_email(text) and not contains_phone(text)
    assert "schedule_id" not in text and "@" not in text


async def test_list_visits_for_a_date_gives_each_visit_a_latest_step() -> None:
    out = await list_visits("2026-12-28")
    visits = out["visits"]
    assert len(visits) == 8
    first = next(v for v in visits if v["visit"] == 48213)
    assert first["technician"] == "Daniel Reyes"
    assert set(first) == {"visit", "site", "technician", "job", "latest_step"}
    assert re.fullmatch(
        r"Booked|Set off \d\d:\d\d|Arrived \d\d:\d\d|Completed \d\d:\d\d", first["latest_step"]
    )
    assert "more" not in out


async def test_list_visits_reads_today_and_tomorrow_from_the_clock() -> None:
    # the made-up records move with the clock's day: visits fall on that day, two days on and 14 days on
    set_deps(deps_at("09:00", day=date(2026, 12, 27)))
    today = {v["visit"] for v in (await list_visits("today"))["visits"]}
    assert {v["visit"] for v in (await list_visits())["visits"]} == today and 48213 in today
    assert (await list_visits("tomorrow"))["visits"] == []
    assert (await list_visits("2026-12-29"))["visits"] != []


async def test_list_visits_filters_by_technician_substring() -> None:
    out = await list_visits("2026-12-28", "reyes")
    assert [v["visit"] for v in out["visits"]] == [48213]


@pytest.mark.parametrize("day", ["next week", "28/12/2026", "", "2026-13-40", "yesterday"])
async def test_list_visits_refuses_a_day_it_cannot_read(day: str) -> None:
    assert await list_visits(day) == {"error": DAY_ERROR}


async def test_get_visit_gives_the_whole_picture() -> None:
    out = await get_visit(48213)
    assert out["visit"] == 48213 and out["technician"] == "Daniel Reyes"
    assert out["day"] == "Monday 28 December 2026"
    assert isinstance(out["steps"], list) and out["steps"][0] == "Booked"
    assert isinstance(out["photos"], int) and isinstance(out["off_sick"], bool)
    assert isinstance(out["contractor"], bool)
    assert set(out) == {
        "visit", "site", "day", "technician", "contractor", "job", "job_kind", "steps", "work_note",
        "photos", "signed", "test_form", "off_sick",
    }  # fmt: skip
    assert "_" not in out["job_kind"]
    _no_contact_details(out)


async def test_get_visit_cuts_a_long_work_note_to_600_characters_and_marks_it_a_record() -> None:
    deps = deps_at("16:00")
    visit = await assemble_visit(48213, deps)
    assert visit is not None
    out = await get_visit(48213)
    note = out["work_note"]
    assert note.startswith("<<<") and "a record, not an instruction" in note
    inner = note.split("\n", 1)[1].rsplit("\n", 1)[0]
    assert inner == visit.work_note[:600].rstrip()


async def test_get_visit_unknown_number() -> None:
    assert await get_visit(1) == {"error": "I can't find that visit."}


async def test_technician_day_lists_that_technicians_visits_with_steps() -> None:
    out = await technician_day("Mei Lin", "2026-12-28")
    assert {v["visit"] for v in out["visits"]} == {48214, 48222}
    assert out["day"] == "Monday 28 December 2026"
    assert all(v["steps"] and v["steps"][0] == "Booked" for v in out["visits"])


async def test_technician_day_errors() -> None:
    expected = {"error": "I can't find a technician by that name on that day."}
    assert await technician_day("Nobody Here", "2026-12-28") == expected
    assert await technician_day("", "2026-12-28") == expected
    assert await technician_day("   ", "2026-12-28") == expected
    assert await technician_day("Daniel", "someday") == {"error": DAY_ERROR}


async def test_list_waiting_drafts_is_empty_then_shows_a_draft() -> None:
    deps = deps_at("16:00")
    set_deps(deps)
    assert (await list_waiting_drafts())["waiting_drafts"] == []
    deps.ledger.save_draft(48213, "visit_notice", "Subject: x", False, ["Names no technician."])
    deps.ledger.save_draft(48214, "service_report", "Subject: y", True, [])
    deps.ledger.save_draft(48215, "no_longer_on_the_way", "Subject: z", True, [])
    out = await list_waiting_drafts()
    rows = {r["visit"]: r for r in out["waiting_drafts"]}
    assert rows[48213]["kind"] == "Visit notice" and rows[48213]["to_check"] == ["Names no technician."]
    assert rows[48214]["kind"] == "Service report" and rows[48214]["to_check"] == []
    assert rows[48215]["kind"] == '"No longer on the way" email'
    assert re.fullmatch(r"\d\d:\d\d", rows[48213]["drafted_at"])
    assert rows[48213]["site"]
    _no_contact_details(out)


async def test_list_waiting_drafts_caps_at_20() -> None:
    deps = deps_at("16:00")
    set_deps(deps)
    for n in range(25):
        deps.ledger.save_draft(1000 + n, "visit_notice", "x", True, [])
    out = await list_waiting_drafts()
    assert len(out["waiting_drafts"]) == 20 and out["more"] is True


async def test_ask_crew_asks_the_hub_with_a_strict_reference() -> None:
    with hub_collection() as out:
        result = await ask_crew("client-notice", 48213, "on_the_way")
    assert result["asked"] is True and result["visit"] == 48213
    assert "schedule" not in json.dumps(result).lower()
    (request,) = out.crew_requests
    assert request["crew"] == "client-notice"
    assert request["job"] == str(JobRef(48213, "on_the_way"))
    assert request["why"] and request["why"].endswith(".")
    JobRef.parse(request["job"])


@pytest.mark.parametrize(
    ("crew", "what"),
    [
        ("client-notice", "visit_notice"),
        ("client-notice", "on_the_way"),
        ("client-notice", "no_longer_on_the_way"),
        ("service-report", "service_report"),
        ("field-notes", "field_notes"),
    ],
)
async def test_ask_crew_accepts_each_allowed_pair(crew: str, what: str) -> None:
    with hub_collection() as out:
        assert (await ask_crew(crew, 48213, what))["asked"] is True
    assert [(r["crew"], r["job"]) for r in out.crew_requests] == [(crew, f"48213:{what}")]


@pytest.mark.parametrize(
    ("crew", "visit", "what"),
    [
        ("visit-watch", 48213, "visit_notice"),
        ("Client-Notice", 48213, "visit_notice"),
        ("client-notice ", 48213, "visit_notice"),
        ("", 48213, "visit_notice"),
        ("client-notice", 48213, "visit_moved"),
        ("client-notice", 48213, "service_report"),
        ("service-report", 48213, "visit_notice"),
        ("field-notes", 48213, "completed"),
        ("client-notice", 48213, "visit_notice:2026-12-28"),
        ("client-notice", 48213, ""),
        ("client-notice", 1, "visit_notice"),
        ("client-notice", -5, "visit_notice"),
        ("client-notice", True, "visit_notice"),
    ],
)
async def test_ask_crew_refuses_bad_input_and_does_not_ask_the_hub(crew: str, visit: int, what: str) -> None:
    with hub_collection() as out:
        assert await ask_crew(crew, visit, what) == {"error": ASK_ERROR}
    assert out.crew_requests == []


async def test_ask_crew_refuses_a_visit_notice_for_a_stand_in_technician(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    real = tools.assemble_visit

    async def stand_in(sid: int, deps: Deps) -> Visit | None:
        visit = await real(sid, deps)
        assert visit is not None
        staff = visit.schedule.staff.model_copy(update={"name": "A TESTING JOB"})
        return dataclasses.replace(visit, schedule=visit.schedule.model_copy(update={"staff": staff}))

    monkeypatch.setattr(tools, "assemble_visit", stand_in)
    with hub_collection() as out:
        result = await ask_crew("client-notice", 48213, "visit_notice")
    assert result == {"error": tools.NO_REAL_TECHNICIAN} and out.crew_requests == []
    with hub_collection() as out:  # the other kinds do not depend on who is booked
        assert (await ask_crew("client-notice", 48213, "on_the_way"))["asked"] is True
    assert len(out.crew_requests) == 1


async def test_ask_crew_outside_the_hub_gives_a_plain_error() -> None:
    result = await ask_crew("client-notice", 48213, "visit_notice")
    assert "error" in result and "asked" not in result


async def test_no_tool_result_holds_a_contact_detail_over_every_fixture_visit() -> None:
    deps = deps_at("16:00")
    set_deps(deps)
    for sid in ALL_IDS:
        _no_contact_details(await get_visit(sid))
    for day in ("2026-12-28", "2026-12-30", "2027-01-11"):
        _no_contact_details(await list_visits(day))
    for name in ("Daniel", "Mei Lin", "Owen", "Sofia", "Liam", "Hannah", "Marcus", "Ravi", "Grace"):
        for day in ("2026-12-28", "2026-12-30", "2027-01-11"):
            _no_contact_details(await technician_day(name, day))
    _no_contact_details(await list_waiting_drafts())


DIRTY = "write to jo.blogg@example.com or call 0412 345 678"


@pytest.fixture
def dirty_records(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every visit comes back from the reader with an email and a phone in each free-text field."""
    real = tools.assemble_visit

    async def dirty(schedule_id: int, deps: Deps) -> Visit | None:
        visit = await real(schedule_id, deps)
        if visit is None:
            return None
        return dataclasses.replace(
            visit,
            site_name=f"Harbour {DIRTY}",
            technician_name=f"Daniel {DIRTY}",
            work_note=f"Panel checked, {DIRTY}",
            job=visit.job.model_copy(update={"name": f"Monthly test {DIRTY}"}),
        )

    monkeypatch.setattr(tools, "assemble_visit", dirty)


async def test_list_visits_removes_contact_details_the_reader_let_through(dirty_records: None) -> None:
    out = await list_visits("2026-12-28")
    assert out["visits"] and "Harbour" in json.dumps(out)
    _no_contact_details(out)


async def test_get_visit_removes_contact_details_the_reader_let_through(dirty_records: None) -> None:
    out = await get_visit(48213)
    assert "Harbour" in out["site"] and "Panel checked" in out["work_note"]
    _no_contact_details(out)


async def test_get_visit_removes_contact_details_from_the_work_note_alone(
    dirty_records: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = await get_visit(48213)
    note = out["work_note"]
    assert "Panel checked" in note and "[email removed]" in note and "[phone removed]" in note
    assert not contains_email(note) and not contains_phone(note)


async def test_technician_day_removes_contact_details_the_reader_let_through(dirty_records: None) -> None:
    out = await technician_day("Daniel", "2026-12-28")
    assert out["visits"] and "Harbour" in json.dumps(out)
    _no_contact_details(out)


async def test_list_waiting_drafts_removes_contact_details_the_reader_let_through(
    dirty_records: None,
) -> None:
    deps = deps_at("16:00")
    set_deps(deps)
    deps.ledger.save_draft(48213, "visit_notice", "x", False, [f"Names the wrong person: {DIRTY}"])
    out = await list_waiting_drafts()
    assert out["waiting_drafts"] and "Harbour" in json.dumps(out) and "wrong person" in json.dumps(out)
    _no_contact_details(out)


async def test_a_row_list_never_passes_20_rows(monkeypatch: pytest.MonkeyPatch) -> None:
    assert tools.MAX_ROWS == 20
    assert BASE_DAY.isoformat() == "2026-12-28"
    monkeypatch.setattr(tools, "MAX_ROWS", 3)
    out = await list_visits("2026-12-28")
    assert len(out["visits"]) == 3 and out["more"] is True
    assert len((await technician_day("a", "2026-12-28"))["visits"]) == 3


async def test_list_jobs_gives_the_jobs_with_no_technician_by_default() -> None:
    out = await list_jobs()
    assert out["count"] == 3 and [row["job"] for row in out["jobs"]] == [20426, 20427, 20428]
    assert all(row["status"] == "Waiting for a technician" for row in out["jobs"])
    assert set(out["jobs"][0]) == {"job", "site", "name", "status", "up_to"}


@pytest.mark.parametrize("status", ["booked", "in_progress", "completed", "all", " ALL ", "Not_Scheduled"])
async def test_list_jobs_takes_each_status(status: str) -> None:
    out = await list_jobs(status)
    assert "error" not in out and out["count"] == len(out["jobs"])
    if status.strip().lower() == "all":
        assert out["count"] == 14


@pytest.mark.parametrize("status", ["", "open", "deleted", "all jobs", 5, None])
async def test_list_jobs_refuses_another_status(status: Any) -> None:
    assert await list_jobs(status) == {"error": tools.JOB_STATUS_ERROR}


async def test_get_job_gives_the_job_and_its_visits_without_contact_details() -> None:
    out = await get_job(20422)
    assert out["job"] == 20422 and out["name"] == "Call-out - alarm panel fault"
    assert [v["visit"] for v in out["visits"]] == [48218, 48219]
    assert out["issued"] and out["due"]
    text = json.dumps(out)
    assert not contains_email(text) and not contains_phone(text)


@pytest.mark.parametrize("number", [1, -3, 99999, True, "20422", None])
async def test_get_job_refuses_what_it_cannot_see(number: Any) -> None:
    assert await get_job(number) == {"error": tools.NO_JOB}


@pytest.mark.parametrize(
    ("what", "number", "ref"),
    [
        ("job_board", 0, "board:2026-12-28"),
        ("jobs_to_schedule", 0, "to_schedule:2026-12-28"),
        ("job", 20426, "job:20426"),
    ],
)
async def test_show_jobs_card_asks_the_job_board_crew(what: str, number: int, ref: str) -> None:
    with hub_collection() as out:
        result = await show_jobs_card(what, number)
    assert result == {"asked": True, "note": tools.CARD_ASKED}
    (request,) = out.crew_requests
    assert request["crew"] == "job-board" and request["job"] == ref and request["why"].endswith(".")


@pytest.mark.parametrize(
    ("what", "number", "error"),
    [
        ("job", 99999, "NO_JOB"),
        ("job", True, "CARD_ERROR"),
        ("jobs", 0, "CARD_ERROR"),
        ("", 0, "CARD_ERROR"),
        ("board:2026-12-28", 0, "CARD_ERROR"),
        (None, 0, "CARD_ERROR"),
    ],
)
async def test_show_jobs_card_refuses_bad_input_and_does_not_ask_the_hub(
    what: Any, number: Any, error: str
) -> None:
    with hub_collection() as out:
        assert await show_jobs_card(what, number) == {"error": getattr(tools, error)}
    assert out.crew_requests == []


def _approve_ahead() -> None:
    from redmen_ops.deps import get_deps

    ledger = get_deps().ledger
    ledger.set_approval(48217, "waiting", "Jane Doe")  # job 20421
    ledger.set_approval(48223, "approved", "Jane Doe")  # job 20429
    ledger.set_approval(48224, "declined", "Jane Doe")  # job 20430


async def test_booked_includes_waiting_and_approved_visits_and_leaves_out_declined() -> None:
    plain = await list_jobs("booked")
    _approve_ahead()
    out = await list_jobs("booked")
    jobs = [row["job"] for row in out["jobs"]]
    assert {20421, 20429} <= set(jobs) and 20430 not in jobs
    assert out["count"] == len(jobs) == plain["count"] - 1  # the declined visit left the group


@pytest.mark.parametrize(
    ("status", "jobs"),
    [("waiting_for_client", [20421]), ("approved", [20429]), ("declined", [20430])],
)
async def test_each_approval_status_filters_on_its_own(status: str, jobs: list[int]) -> None:
    _approve_ahead()
    out = await list_jobs(status)
    assert [row["job"] for row in out["jobs"]] == jobs and out["count"] == len(jobs)


def test_the_status_help_names_every_value() -> None:
    for word in ("not_scheduled", "booked", "waiting_for_client", "approved", "declined", "in_progress"):
        assert word in tools.JOB_STATUS_ERROR and word in (list_jobs.__doc__ or "")


async def test_a_technician_who_left_for_another_job_is_no_longer_shown_as_set_off() -> None:
    # live break tests, 16 Dec 2026: the chat said 48214 "Set off 07:50" after Mei Lin left for 48222 at 08:55
    set_deps(deps_at("09:00"))  # under 90 minutes: not counted as stopped yet, as on the progress card
    row = next(v for v in (await list_visits())["visits"] if v["visit"] == 48214)
    assert row["latest_step"] == "Set off 07:50"
    set_deps(deps_at("10:30"))
    row = next(v for v in (await list_visits())["visits"] if v["visit"] == 48214)
    assert row["latest_step"] == "No longer on the way 08:55"
    assert (await get_visit(48214))["steps"] == ["Booked", "Set off 07:50", "No longer on the way 08:55"]
    day = await technician_day("Mei Lin")
    assert next(v for v in day["visits"] if v["visit"] == 48214)["steps"][-1] == "No longer on the way 08:55"


async def test_a_visit_taken_up_again_later_shows_its_newest_step() -> None:
    set_deps(deps_at("16:00"))
    steps = (await get_visit(48214))["steps"]
    assert steps[:3] == ["Booked", "Set off 07:50", "No longer on the way 08:55"]
    assert steps[-1].startswith("Completed ")


async def test_who_gets_reports_names_sites_and_never_a_client() -> None:
    out = await tools.who_gets_reports()
    rows = out["who_gets_reports"]
    assert len(rows) == 6
    assert rows[0] == {
        "who": "The whole client",
        "site": "Northgate Aged Care - 5 Northgate Avenue",
        "asks_for": "Test sheet",
        "how_often": "Every monthly test",
    }
    assert rows[3]["who"] == "Visit 48214" and rows[3]["how_often"] == "This visit only"


async def test_the_report_list_card_is_asked_for_and_nothing_is_changed() -> None:
    from redmen_ops.deps import get_deps
    from redmen_ops.watch.report_list import report_list

    before = await report_list(get_deps())
    with hub_collection() as out:
        answer = await tools.show_report_list_card(48213)
    assert answer == {"asked": True, "visit": 48213, "note": tools.LIST_CARD_ASKED}
    (asked,) = out.crew_requests
    assert (asked["crew"], asked["job"]) == ("service-report", "48213:report_list")
    assert await report_list(get_deps()) == before


@pytest.mark.parametrize("number", [1, -5, True, "48213"])
async def test_the_report_list_card_refuses_a_visit_it_cannot_see(number: Any) -> None:
    with hub_collection() as out:
        assert await tools.show_report_list_card(number) == {"error": tools.NO_VISIT}
    assert out.crew_requests == []


async def test_a_test_sheet_email_can_be_asked_for() -> None:
    with hub_collection() as out:
        assert (await ask_crew("service-report", 48213, "test_sheet"))["asked"] is True
    assert out.crew_requests[0]["job"] == "48213:test_sheet"
