from typing import Any

import pytest
from helpers import assert_only_a_failure_card, deps_at, run_crew
from redadair_hub_agent import CrewResult

from redmen_ops.crews import visit_watch
from redmen_ops.deps import set_deps
from redmen_ops.domain.job_ref import EventKind
from redmen_ops.watch.events import detect_events, find_for


async def run(ref: str, hhmm: str) -> tuple[CrewResult, list[dict[str, Any]]]:
    return await run_crew(visit_watch.run, ref, deps_at(hhmm), "visit_watch")


async def test_visit_watch_finds_one_item_per_status() -> None:
    set_deps(deps_at("10:30"))
    items = await visit_watch.find()
    set_deps(None)
    jobs = {i["job"] for i in items}
    assert jobs >= {"48213:assigned", "48213:travelling", "48213:onsite", "48213:completed"}
    assert len(jobs) == len(items)
    assert all(set(i) == {"job", "why"} and i["why"] for i in items)


async def test_find_for_takes_the_kinds_asked_for() -> None:
    set_deps(deps_at("10:30"))
    items = await find_for({EventKind.FIELD_NOTES}, lambda e: f"{e.schedule_id}:field_notes")
    set_deps(None)
    assert items and all(i["job"].endswith(":field_notes") for i in items)
    assert "48213:field_notes" in {i["job"] for i in items}


async def test_a_why_has_no_ids() -> None:
    set_deps(deps_at("10:30"))
    items = await visit_watch.find()
    set_deps(None)
    assert not any("48213" in i["why"] for i in items)


async def test_the_progress_card_keeps_one_id_per_visit() -> None:
    _, first = await run("48213:travelling", "10:30")
    _, second = await run("48213:onsite", "10:30")
    assert first[0]["id"] == second[0]["id"] == "visit-48213"


async def test_the_result_is_done_with_the_job_as_fingerprint() -> None:
    result, cards = await run("48213:completed", "10:30")
    assert result.outcome == "done" and result.fingerprint == "48213:completed"
    assert len(cards) == 1


async def test_no_arrival_after_90_minutes_is_flagged_on_the_card() -> None:
    _, cards = await run("48215:travelling", "11:30")
    warn = {"label": "Check", "value": "No arrival recorded 90 minutes after setting off", "tone": "warn"}
    assert warn in cards[0]["facts"]


async def test_the_no_arrival_item_appears_by_itself_when_the_time_passes() -> None:
    set_deps(deps_at("10:25"))
    before = {i["job"] for i in await visit_watch.find()}
    set_deps(None)
    set_deps(deps_at("10:35"))
    items = await visit_watch.find()
    set_deps(None)
    assert "48215:no_arrival" not in before
    item = next(i for i in items if i["job"] == "48215:no_arrival")
    assert item["why"] == "No arrival recorded at 10:30"


async def test_the_no_arrival_item_refreshes_the_progress_card_with_the_flag() -> None:
    result, cards = await run("48215:no_arrival", "10:35")
    assert result.outcome == "done" and cards[0]["id"] == "visit-48215"
    checks = [f["value"] for f in cards[0]["facts"] if f["label"] == "Check"]
    assert "No arrival recorded 90 minutes after setting off" in checks
    # the flag is a check, not a step: it is shown once
    assert sum("No arrival recorded" in f["label"] + f["value"] for f in cards[0]["facts"]) == 1


async def test_no_other_crew_reacts_to_no_arrival() -> None:
    from redmen_ops.crews import client_notice, field_notes, service_report

    set_deps(deps_at("15:30"))
    try:
        for crew in (client_notice, field_notes, service_report):
            assert not [i for i in await crew.find() if "no_arrival" in i["job"]]
    finally:
        set_deps(None)


async def test_a_late_status_is_flagged() -> None:
    _, cards = await run("48215:travelling", "10:30")
    values = [f["value"] for f in cards[0]["facts"] if f["label"] == "Check"]
    assert "Set off at 09:00, received at 09:47" in values


async def test_a_visit_with_no_trouble_has_no_check_fact() -> None:
    _, cards = await run("48213:onsite", "10:30")
    assert not [f for f in cards[0]["facts"] if f["label"] == "Check"]


async def test_a_bad_job_reference_gives_failed_and_no_card() -> None:
    for bad in ("nonsense", "48213:bogus", "x:y:z"):
        result, cards = await run(bad, "10:30")
        assert result.outcome == "failed" and cards == []
        assert result.why == "That is not a visit this crew knows."


async def test_a_visit_that_is_gone_gives_done_and_a_stopped_card() -> None:
    result, cards = await run("99999:completed", "10:30")
    assert result.outcome == "done" and result.why == "The visit is no longer booked."
    assert cards[0]["icon"] == "stopped" and cards[0]["title"] == "This visit is no longer booked"


async def test_an_unexpected_error_gives_failed_and_no_card(monkeypatch: pytest.MonkeyPatch) -> None:
    async def boom(*_a: object, **_k: object) -> None:
        raise RuntimeError("secret detail")

    monkeypatch.setattr(visit_watch, "assemble_visit", boom)
    result, cards = await run("48213:onsite", "10:30")
    assert result.outcome == "failed" and cards == []
    assert result.why == "Something went wrong reading this visit. Nothing was changed."


async def test_a_break_after_the_visit_was_read_posts_one_stopped_card(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def boom(*_a: object, **_k: object) -> None:
        raise RuntimeError("x")

    monkeypatch.setattr(visit_watch, "progress_card", boom)
    result, cards = await run("48213:onsite", "10:30")
    assert result.outcome == "failed"
    assert_only_a_failure_card(cards, 48213)


async def test_no_arrival_is_not_flagged_when_the_visit_is_already_stopped() -> None:
    _, cards = await run("48214:stopped", "09:30")  # a STOPPED event is present at 09:30
    facts = cards[0]["facts"]
    assert "No longer on the way" in [f["label"] for f in facts]
    assert not [f for f in facts if f["value"].startswith("No arrival recorded")]


async def test_no_arrival_is_flagged_for_travelling_only() -> None:
    _, cards = await run("48215:travelling", "11:30")
    values = [f["value"] for f in cards[0]["facts"] if f["label"] == "Check"]
    assert "No arrival recorded 90 minutes after setting off" in values


async def test_the_refs_the_look_emits_run_to_done() -> None:
    first = deps_at("07:00")
    await detect_events(first)  # the first look records the day the visit was booked for
    later = deps_at("10:30", ledger=first.ledger)
    result, cards = await run_crew(visit_watch.run, "48217:moved:2027-01-11", later, "visit_watch")
    assert result.outcome == "done" and cards[0]["id"] == "visit-48217"
    stopped, cards = await run("48214:stopped", "10:30")
    assert stopped.outcome == "done" and cards[0]["id"] == "visit-48214"
    set_deps(later)
    emitted = {i["job"] for i in await visit_watch.find()}
    set_deps(None)
    assert {"48217:moved:2027-01-11", "48214:stopped"} <= emitted


async def test_the_failure_log_holds_no_contact_details(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    async def boom(*_a: object, **_k: object) -> None:
        raise ValueError("bad contact tom.whelan@harbourstreetdental.example 0400 555 027")

    monkeypatch.setattr(visit_watch, "assemble_visit", boom)
    with caplog.at_level("DEBUG"):
        result, cards = await run("48213:onsite", "10:30")
    assert result.outcome == "failed" and cards == []
    text = caplog.text
    assert "ValueError" in text
    assert "tom.whelan" not in text and "harbourstreetdental" not in text and "555 027" not in text
