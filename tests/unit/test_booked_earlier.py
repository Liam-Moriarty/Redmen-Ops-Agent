"""Visits already booked when Redmen Ops was connected still get their visit notice, or the call card when it
is too late for one."""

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
    earlier = (":booked_earlier", ":call_earlier")
    assert first and not any(job.endswith(earlier) for job in first)
    second = await find_at("07:50", ledger)
    assert second[: len(first)] == first  # what the Hub already knows comes first, unchanged
    added = second[len(first) :]
    assert added and all(job.endswith(earlier) for job in added)
    # a visit whose notice is due comes back as booked_earlier; one too close for a notice as call_earlier
    notices = {job.split(":")[0] for job in first if job.endswith(":visit_notice")}
    calls = {job.split(":")[0] for job in first if job.endswith(":call_ahead")}
    assert notices == {"48217", "48223", "48224"} and "48213" in calls
    assert {job.split(":")[0] for job in added if job.endswith(":booked_earlier")} == notices
    assert {job.split(":")[0] for job in added if job.endswith(":call_earlier")} == calls


async def test_a_visit_whose_notice_was_drafted_is_no_longer_added(tmp_path: Path) -> None:
    ledger = Ledger(tmp_path / "ledger.sqlite3")
    await find_at("07:40", ledger)
    result, cards = await run_crew(
        client_notice.run, "48217:booked_earlier", deps_at("07:50", ledger), "client-notice"
    )
    assert result.outcome == "needs_a_person" and cards[0]["id"] == "visit_notice-48217"
    assert cards[0]["title"].startswith("Visit notice to approve")
    assert "48217:booked_earlier" not in await find_at("08:00", ledger)


async def test_a_visit_whose_call_card_was_posted_is_no_longer_added(tmp_path: Path) -> None:
    ledger = Ledger(tmp_path / "ledger.sqlite3")
    await find_at("07:00", ledger)
    assert "48216:call_earlier" in await find_at("07:10", ledger)
    result, (card,) = await run_crew(
        client_notice.run, "48216:call_earlier", deps_at("07:10", ledger), "client-notice"
    )
    assert result.outcome == "done" and card["id"] == "call-48216"
    assert "48216:call_earlier" not in await find_at("07:20", ledger)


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
