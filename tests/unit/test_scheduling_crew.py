from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pytest
from helpers import deps_at, run_crew

from redmen_ops.crews import scheduling
from redmen_ops.deps import Deps, set_deps
from redmen_ops.domain.simpro_models import ActivitySchedule, Job
from redmen_ops.guardrails.redact import redact
from redmen_ops.store.ledger import Ledger


def facts(card: dict[str, Any]) -> list[tuple[str, str]]:
    return [(f["label"], f["value"]) for f in card["facts"]]


async def find_with(deps: Deps) -> list[dict[str, str]]:
    set_deps(deps)
    try:
        return await scheduling.find()
    finally:
        set_deps(None)


class EditedJobs:
    """The made-up reader with some jobs changed: for jobs that are old or no longer pending."""

    def __init__(self, inner: Any, changes: dict[int, dict[str, Any]]) -> None:
        self._inner = inner
        self._changes = changes

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)

    def _edit(self, job: Job) -> Job:
        return job.model_copy(update=self._changes.get(job.id, {}))

    async def list_jobs(self) -> list[Job]:
        return [self._edit(j) for j in await self._inner.list_jobs()]

    async def get_job(self, job_id: int) -> Job | None:
        job = await self._inner.get_job(job_id)
        return self._edit(job) if job is not None else None


class Everyone:
    """The made-up reader with every technician away on every day."""

    def __init__(self, inner: Any) -> None:
        self._inner = inner

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)

    async def list_activity_schedules(self, staff_id: int, day: date) -> list[ActivitySchedule]:
        return [
            ActivitySchedule.model_validate(
                {"ID": 1, "Staff": {"ID": staff_id, "Name": "x"}, "Date": day, "Activity": {"Name": "Leave"}}
            )
        ]


async def test_the_first_read_gives_nothing(tmp_path: Path) -> None:
    deps = deps_at("07:00", Ledger(tmp_path / "l.sqlite3"))
    assert await find_with(deps) == []


async def test_the_next_read_lists_the_three_waiting_jobs(tmp_path: Path) -> None:
    deps = deps_at("07:00", Ledger(tmp_path / "l.sqlite3"))
    await find_with(deps)
    items = await find_with(deps)
    assert [i["job"] for i in items] == ["schedule:20426", "schedule:20427", "schedule:20428"]
    assert all(i["why"] == "A job waiting for a technician" for i in items)


async def test_a_job_issued_more_than_14_days_ago_or_not_pending_is_not_listed(tmp_path: Path) -> None:
    deps = deps_at("07:00", Ledger(tmp_path / "l.sqlite3"))
    old = date(2026, 12, 28) - timedelta(days=15)
    edited = EditedJobs(deps.simpro, {20426: {"date_issued": old}, 20427: {"stage": "Progress"}})
    deps = replace(deps, simpro=edited)
    await find_with(deps)
    assert [i["job"] for i in await find_with(deps)] == ["schedule:20428"]


async def test_the_card_proposes_a_day_and_technicians() -> None:
    result, (card,) = await run_crew(scheduling.run, "schedule:20426", deps_at("07:00"), "scheduling")
    assert result.outcome == "done" and result.fingerprint == "schedule:20426"
    assert card["title"] == "Proposed technician: Northgate Aged Care - 5 Northgate Avenue"
    assert card["id"] == "schedule-20426" and card["job"] == "20426"
    assert card["icon"] == "decide" and card["actions"] == []
    assert facts(card)[:-1] == [
        ("Job", "Replacement of emergency exit light fittings"),
        ("Due", "Friday 15 January 2027"),
        ("Proposed day", "Monday 11 January 2027"),
        ("Technician", "Daniel Reyes (0 h already booked)"),
        ("Technician", "Hannah Doyle (0 h already booked)"),
        ("Technician", "Liam Kerr (0 h already booked)"),
        ("Checked", "Who is free that day"),
        ("Skills, certificate and licence", "checked"),
        ("Not checked yet", "Tools and gear"),
        ("Next", "Staff book the visit in Simpro. Redmen Ops does not book it."),
    ]
    warn = [f["label"] for f in card["facts"] if f["tone"] == "warn"]
    assert warn == ["Not checked yet"]


async def test_the_card_says_to_schedule_by_hand_when_nobody_is_free() -> None:
    deps = deps_at("07:00")
    deps = replace(deps, simpro=Everyone(deps.simpro))
    result, (card,) = await run_crew(scheduling.run, "schedule:20427", deps, "scheduling")
    assert result.outcome == "done" and card["title"].startswith("Schedule by hand: ")
    shown = dict(facts(card))
    assert shown["Why"] == "Nobody is free before the due date."
    assert shown["Next"] == "Schedule this job by hand in Simpro."
    assert "Proposed day" not in shown and "Technician" not in shown


async def test_a_job_is_proposed_once(tmp_path: Path) -> None:
    ledger = Ledger(tmp_path / "l.sqlite3")
    _, cards = await run_crew(scheduling.run, "schedule:20426", deps_at("07:00", ledger), "scheduling")
    assert len(cards) == 1
    second, again = await run_crew(scheduling.run, "schedule:20426", deps_at("08:00", ledger), "scheduling")
    assert second.outcome == "done" and again == []


async def test_a_job_already_booked_gets_no_card() -> None:
    result, cards = await run_crew(scheduling.run, "schedule:20417", deps_at("07:00"), "scheduling")
    assert result.outcome == "done" and cards == []
    assert "already booked" in result.why


async def test_a_failure_gives_the_claim_back(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    ledger = Ledger(tmp_path / "l.sqlite3")

    def broken(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError("the Hub is down")

    monkeypatch.setattr(scheduling, "schedule_card", broken)
    result, cards = await run_crew(scheduling.run, "schedule:20426", deps_at("07:00", ledger), "scheduling")
    assert result.outcome == "failed"
    assert [c["icon"] for c in cards] == ["stopped"] and cards[0]["job"] == "20426"
    assert not ledger.is_claimed(20426, scheduling.CLAIM)


@pytest.mark.parametrize("ref", ["schedule:", "schedule:abc", "job:20426", "20426", "schedule:20426:x"])
async def test_a_bad_reference_gives_failed(ref: str) -> None:
    result, cards = await run_crew(scheduling.run, ref, deps_at("07:00"), "scheduling")
    assert result.outcome == "failed" and cards == []


async def test_an_unknown_job_gets_a_not_found_card() -> None:
    result, (card,) = await run_crew(scheduling.run, "schedule:99999", deps_at("07:00"), "scheduling")
    assert result.outcome == "done" and card["title"] == "That job was not found"


async def test_no_card_holds_contact_details() -> None:
    for ref in ("schedule:20426", "schedule:20427", "schedule:20428"):
        _, (card,) = await run_crew(scheduling.run, ref, deps_at("07:00"), "scheduling")
        text = repr(card)
        assert "@" not in text and "0400" not in text and redact(text) == text


async def test_reschedule_reference_proposes_from_the_asked_date(tmp_path: Path) -> None:
    # 20421 is booked already: a client asked for another date, so it is proposed again, from that date
    ledger = Ledger(tmp_path / "l.sqlite3")
    ref = "reschedule:20421:2026-12-30"  # before its due date (31 Dec)
    result, (card,) = await run_crew(scheduling.run, ref, deps_at("07:00", ledger), "scheduling")
    assert result.outcome == "done" and result.fingerprint == ref
    assert card["id"] == "schedule-20421"
    shown = dict(facts(card))
    assert shown["For a new date the client asked for"] == "Wednesday 30 December 2026"
    assert shown["Proposed day"] == "Wednesday 30 December 2026"  # not the two-week start
    assert not ledger.is_claimed(20421, scheduling.CLAIM)
    again, (card2,) = await run_crew(scheduling.run, ref, deps_at("07:05", ledger), "scheduling")
    assert again.outcome == "done" and card2["id"] == "schedule-20421"  # no claim: each new date is proposed


@pytest.mark.parametrize(
    "ref", ["reschedule:20421", "reschedule:20421:2027-13-01", "reschedule:x:2027-01-20"]
)
async def test_a_bad_reschedule_reference_gives_failed(ref: str) -> None:
    result, cards = await run_crew(scheduling.run, ref, deps_at("07:00"), "scheduling")
    assert result.outcome == "failed" and cards == []


async def test_a_date_asked_for_after_the_due_date_is_proposed_and_the_card_says_so(tmp_path: Path) -> None:
    ledger = Ledger(tmp_path / "l.sqlite3")
    ref = "reschedule:20421:2027-01-11"  # after its due date (31 Dec)
    result, (card,) = await run_crew(scheduling.run, ref, deps_at("07:00", ledger), "scheduling")
    assert result.outcome == "done" and result.why == "A technician and a day are proposed."
    shown = dict(facts(card))
    assert shown["Proposed day"] == "Monday 11 January 2027"
    assert shown["Check"] == "The date asked for is after the due date"
    assert "Nobody is free before the due date." not in repr(card)
