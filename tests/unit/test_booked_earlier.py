"""Visits already booked when Redmen Ops was connected still get their visit notice."""

from pathlib import Path

from helpers import deps_at, run_crew

from redmen_ops.crews import client_notice
from redmen_ops.deps import set_deps
from redmen_ops.store.ledger import Ledger


async def find_at(hhmm: str, ledger: Ledger) -> list[str]:
    set_deps(deps_at(hhmm, ledger))
    try:
        return [item["job"] for item in await client_notice.find()]
    finally:
        set_deps(None)


async def test_the_first_read_is_unchanged_and_later_reads_add_the_visits_without_a_notice(
    tmp_path: Path,
) -> None:
    ledger = Ledger(tmp_path / "ledger.sqlite3")
    first = await find_at("07:40", ledger)
    assert first and not any(job.endswith(":booked_earlier") for job in first)
    second = await find_at("07:50", ledger)
    assert second[: len(first)] == first  # what the Hub already knows comes first, unchanged
    added = second[len(first) :]
    assert added and all(job.endswith(":booked_earlier") for job in added)
    # a visit whose notice is due comes back as booked_earlier
    notices = {job.split(":")[0] for job in first if job.endswith(":visit_notice")}
    assert notices and "48213" not in notices  # a visit today has nothing to tell
    assert {job.split(":")[0] for job in added} == notices


async def test_a_visit_whose_notice_was_drafted_is_no_longer_added(tmp_path: Path) -> None:
    ledger = Ledger(tmp_path / "ledger.sqlite3")
    await find_at("07:40", ledger)
    result, cards = await run_crew(
        client_notice.run, "48217:booked_earlier", deps_at("07:50", ledger), "client-notice"
    )
    assert result.outcome == "needs_a_person" and cards[0]["id"] == "visit_notice-48217"
    assert cards[0]["title"].startswith("Visit notice to approve")
    assert "48217:booked_earlier" not in await find_at("08:00", ledger)


async def test_it_is_never_drafted_twice(tmp_path: Path) -> None:
    ledger = Ledger(tmp_path / "ledger.sqlite3")
    await run_crew(client_notice.run, "48217:visit_notice", deps_at("07:40", ledger), "client-notice")
    result, cards = await run_crew(
        client_notice.run, "48217:booked_earlier", deps_at("07:50", ledger), "client-notice"
    )
    assert result.outcome == "done" and cards == []


async def test_a_visit_already_under_way_gets_no_late_notice(tmp_path: Path) -> None:
    ledger = Ledger(tmp_path / "ledger.sqlite3")
    result, cards = await run_crew(
        client_notice.run, "48213:booked_earlier", deps_at("10:30", ledger), "client-notice"
    )
    assert result.outcome == "done" and cards == []
    assert "under way" in result.why
    assert not ledger.is_claimed(48213, "visit_notice")


async def test_a_visit_that_becomes_due_later_is_offered_once_not_twice(tmp_path: Path) -> None:
    # Hub walk-through, 16 Dec 2026: 48217 moved after the first look and came back as visit_notice and as
    # booked_earlier, so the second run ended without a card and the Hub posted "finished without a draft"
    ledger = Ledger(tmp_path / "ledger.sqlite3")
    first = await find_at("07:00", ledger)  # 48217 is today: no notice yet
    assert not any(job.startswith("48217:") for job in first)
    later = [job for job in await find_at("08:00", ledger) if job.startswith("48217:")]
    assert later == ["48217:visit_notice"]
    assert "48223:booked_earlier" in await find_at(
        "08:10", ledger
    )  # noted by the first look: still made up for
