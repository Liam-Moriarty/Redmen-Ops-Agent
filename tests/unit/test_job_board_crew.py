import base64
from pathlib import Path
from typing import Any

import pytest
from helpers import deps_at, run_crew
from redadair_hub_agent import CrewResult

from redmen_ops.crews import job_board
from redmen_ops.deps import set_deps
from redmen_ops.store.ledger import Ledger


async def run(ref: str, hhmm: str = "07:00") -> tuple[CrewResult, list[dict[str, Any]]]:
    return await run_crew(job_board.run, ref, deps_at(hhmm), "job-board")


def facts(card: dict[str, Any]) -> dict[str, str]:
    return {f["label"]: f["value"] for f in card["facts"]}


async def find_at(hhmm: str, ledger: Ledger) -> list[dict[str, str]]:
    set_deps(deps_at(hhmm, ledger))
    try:
        return await job_board.find()
    finally:
        set_deps(None)


async def test_the_first_read_gives_nothing_and_the_next_gives_the_two_morning_cards(tmp_path: Path) -> None:
    ledger = Ledger(tmp_path / "ledger.sqlite3")
    assert await find_at("07:00", ledger) == []
    items = await find_at("07:10", ledger)
    assert [i["job"] for i in items] == ["to_schedule:2026-12-28", "board:2026-12-28"]
    assert all(i["why"] == "Start of the day" for i in items)
    assert await find_at("15:00", ledger) == items  # the same items all day: the Hub works each once


async def test_no_morning_cards_on_a_saturday_or_a_sunday(tmp_path: Path) -> None:
    # Fernando, 10 Dec 2026: no work on weekends, so no morning cards then
    from datetime import date

    ledger = Ledger(tmp_path / "ledger.sqlite3")

    async def on(day: date, hhmm: str = "09:00") -> list[dict[str, str]]:
        set_deps(deps_at(hhmm, ledger, day=day))
        try:
            return await job_board.find()
        finally:
            set_deps(None)

    await on(date(2027, 1, 1))  # the first read gives nothing
    assert await on(date(2027, 1, 2)) == []  # Saturday
    assert await on(date(2027, 1, 3)) == []  # Sunday
    monday = [i["job"] for i in await on(date(2027, 1, 4))]
    assert monday == ["to_schedule:2027-01-04", "board:2027-01-04"]


async def test_the_board_can_still_be_asked_for_on_a_weekend() -> None:
    from datetime import date

    result, (card,) = await run_crew(
        job_board.run, "board:2027-01-02", deps_at("09:00", day=date(2027, 1, 2)), "job-board"
    )
    assert result.outcome == "done" and card["id"] == "job-board"


async def test_nothing_before_the_day_starts(tmp_path: Path) -> None:
    ledger = Ledger(tmp_path / "ledger.sqlite3")
    assert await find_at("06:00", ledger) == []
    assert await find_at("06:59", ledger) == []
    assert len(await find_at("07:00", ledger)) == 2


async def test_the_jobs_to_schedule_card_lists_the_jobs_with_no_technician() -> None:
    result, (card,) = await run("to_schedule:2026-12-28")
    assert result.outcome == "done" and result.fingerprint == "to_schedule:2026-12-28"
    assert card["title"] == "3 jobs waiting for a technician" and card["id"] == "jobs-to-schedule"
    assert card["icon"] == "info" and card["actions"] == []
    shown = facts(card)
    assert {"Job 20426", "Job 20427", "Job 20428"} <= set(shown)
    assert shown["Job 20426"].startswith("Northgate Aged Care")
    assert "Issued Wednesday 23 December 2026, due Friday 15 January 2027" in shown["Job 20426"]
    assert "Job 20417" not in shown
    (entry,) = card["files"]
    assert entry["name"] == "jobs-to-schedule-2026-12-28.txt"
    assert "Job 20428" in base64.b64decode(entry["b64"]).decode("utf-8")


async def test_the_job_board_shows_every_job_on_one_card() -> None:
    result, (card,) = await run("board:2026-12-28", "10:30")
    assert result.outcome == "done"
    assert card["id"] == "job-board" and card["title"] == "Job board: Monday 28 December 2026"
    shown = facts(card)
    assert shown["Jobs"].startswith("14: ") and "3 waiting for a technician" in shown["Jobs"]
    assert sum(1 for label in shown if label.startswith("Job ")) == 14
    assert "No technician booked yet" in shown["Job 20427"]
    (entry,) = card["files"]
    text = base64.b64decode(entry["b64"]).decode("utf-8")
    assert text.startswith("Job board: Monday 28 December 2026") and text.count("\nJob ") == 14


async def test_asking_again_gives_the_same_card_id() -> None:
    _, (first,) = await run("board:2026-12-28", "08:00")
    _, (second,) = await run("board:2026-12-28", "15:00")
    assert first["id"] == second["id"] == "job-board"
    assert facts(first)["Jobs"] != facts(second)["Jobs"]  # the day moved on


async def test_the_day_in_the_reference_is_not_trusted() -> None:
    _, (card,) = await run("board:2031-01-01")
    assert card["title"] == "Job board: Monday 28 December 2026"


async def test_one_job_gets_its_own_card() -> None:
    result, (card,) = await run("job:20422")
    assert result.outcome == "done" and card["id"] == "job-20422" and card["job"] == "20422"
    assert card["title"].startswith("Job 20422: Ashfield Community Church")
    shown = facts(card)
    assert shown["Job"] == "Call-out - alarm panel fault"
    assert shown["Visit 48218"].startswith("Hannah Doyle, ") and "Visit 48219" in shown
    assert shown["Up to"].startswith("Booked. ")


async def test_a_job_that_cannot_be_seen_gets_a_plain_card() -> None:
    result, (card,) = await run("job:99999")
    assert result.outcome == "done" and card["icon"] == "stopped"
    assert card["title"] == "That job was not found"


@pytest.mark.parametrize(
    "ref",
    [
        "",
        "board",
        "board:today",
        "job:",
        "job:abc",
        "48213:assigned",
        "board:2026-12-28:x",
        "delete:20417",
        "job:-1",
    ],
)
async def test_anything_else_is_refused_without_a_card(ref: str) -> None:
    result, cards = await run(ref)
    assert result.outcome == "failed" and cards == []


async def test_no_card_holds_a_contact_detail() -> None:
    from redmen_ops.guardrails.redact import contains_email, contains_phone

    for ref in ("board:2026-12-28", "to_schedule:2026-12-28", "job:20417"):
        _, cards = await run(ref, "16:00")
        text = str(cards)
        for entry in cards[0]["files"]:
            text += base64.b64decode(entry["b64"]).decode("utf-8")
        assert not contains_email(text) and not contains_phone(text)


async def test_the_board_summary_counts_the_approval_states() -> None:
    deps = deps_at("16:00")  # 20421, 20429 and 20430 are booked ahead
    deps.ledger.set_approval(48217, "waiting", "Jane Doe")
    deps.ledger.set_approval(48223, "approved", "Jane Doe")
    deps.ledger.set_approval(48224, "declined", "Jane Doe")
    result, (card,) = await run_crew(job_board.run, "board:2026-12-28", deps, "job-board")
    assert result.outcome == "done"
    summary = facts(card)["Jobs"]
    for part in ("1 approved", "1 waiting for the client", "1 declined by the client"):
        assert part in summary
    assert "Ravi Menon is booked for" in facts(card)["Job 20430"]


async def test_each_board_line_starts_with_its_state() -> None:
    deps = deps_at("16:00")
    deps.ledger.set_approval(48223, "approved", "Jane Doe")
    deps.ledger.set_approval(48224, "declined", "Jane Doe")
    _, (card,) = await run_crew(job_board.run, "board:2026-12-28", deps, "job-board")
    lines = facts(card)
    assert lines["Job 20429"].startswith("Approved. ")
    assert lines["Job 20430"].startswith("Declined by the client. ")
    assert lines["Job 20426"].startswith("Waiting for a technician. ")
