from typing import Any

import pytest
from helpers import deps_at, run_crew
from redadair_hub_agent import CrewResult

from redmen_ops.crews import visit_watch
from redmen_ops.deps import set_deps
from redmen_ops.domain.job_ref import EventKind
from redmen_ops.watch.events import find_for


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
    _, cards = await run("48214:travelling", "09:30")
    warn = {"label": "Check", "value": "No arrival recorded 90 minutes after setting off", "tone": "warn"}
    assert warn in cards[0]["facts"]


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
