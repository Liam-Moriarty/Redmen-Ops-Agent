"""Shared test helpers. Import with `from helpers import deps_at`."""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path
from tempfile import mkdtemp
from typing import Any

from redadair_hub_agent import CrewJob, CrewResult, Decision
from redadair_hub_agent.app import _OUT, _Out

import redmen_ops
from redmen_ops.clock import SYDNEY
from redmen_ops.deps import Deps, set_deps
from redmen_ops.devtools.collect import collect_cards
from redmen_ops.domain.report_request_models import ReportRequest
from redmen_ops.domain.visit import Visit
from redmen_ops.gateways.fixture_forms import FixtureForms
from redmen_ops.gateways.fixture_report_list import FixtureReportList
from redmen_ops.gateways.fixture_simpro import FixtureSimpro
from redmen_ops.gateways.fixture_whiteboard import FixtureWhiteboard
from redmen_ops.rules import load_rules
from redmen_ops.store.ledger import Ledger
from redmen_ops.watch.assemble import assemble_visit

FIXTURES = Path(redmen_ops.__file__).parent / "fixtures"
BASE_DAY = date(2026, 12, 28)


class FixedClock:
    def __init__(self, day: date, hhmm: str) -> None:
        hour, minute = hhmm.split(":")
        self._now = datetime(day.year, day.month, day.day, int(hour), int(minute), tzinfo=SYDNEY)

    def now(self) -> datetime:
        return self._now


async def visit_at(schedule_id: int, hhmm: str = "16:00") -> Visit:
    """The visit for `schedule_id` as it stands at `hhmm` on the made-up day (late: all has happened)."""
    found = await assemble_visit(schedule_id, deps_at(hhmm))
    assert found is not None
    return found


def deps_at(hhmm: str, ledger: Ledger | None = None, day: date = BASE_DAY) -> Deps:
    """Deps on the made-up records for `day`, with the clock fixed at `hhmm` Sydney time on that day.

    A new ledger on a temporary file unless `ledger` is given (pass one to carry what was seen to a later
    time).
    """
    clock = FixedClock(day, hhmm)
    return Deps(
        simpro=FixtureSimpro(FIXTURES, clock=clock, anchor=day),
        forms=FixtureForms(FIXTURES, anchor=day),
        ledger=ledger if ledger is not None else Ledger(Path(mkdtemp()) / "ledger.sqlite3"),
        clock=clock,
        rules=load_rules(),
        whiteboard=FixtureWhiteboard(FIXTURES, anchor=day),
        reports=FixtureReportList(FIXTURES, anchor=day),
    )


@contextmanager
def hub_collection() -> Iterator[_Out]:
    """Open the kit's collection as the Hub does for one message; `.crew_requests` holds what was asked."""
    out = _Out()
    token = _OUT.set(out)
    try:
        yield out
    finally:
        _OUT.reset(token)


FAILED_WHY = "Something went wrong, so nothing was drafted. Ask Redmen Ops to draft it again."


def assert_only_a_failure_card(cards: list[dict[str, Any]], schedule_id: int) -> None:
    """A failed run or answer leaves exactly one card: the stopped card that tells staff to ask again."""
    assert len(cards) == 1, [c["id"] for c in cards]
    (card,) = cards
    assert card["id"] == f"stopped-{schedule_id}" and card["icon"] == "stopped" and not card["actions"]
    assert card["title"].startswith("Could not finish: ") and card["files"] == []
    assert [f["value"] for f in card["facts"] if f["label"] == "Why"] == [FAILED_WHY]


async def run_decision(fn: Any, decision: Decision, deps: Deps) -> tuple[CrewResult, list[dict[str, Any]]]:
    """Answer a card the way the Hub does and return the result and the cards produced."""
    set_deps(deps)
    out = _Out()
    token = _OUT.set(out)
    try:
        result = await fn(decision)
    finally:
        _OUT.reset(token)
        set_deps(None)
    return result, list(out.cards)


async def run_crew(
    fn: Any, job_ref: str, deps: Deps, crew_key: str
) -> tuple[CrewResult, list[dict[str, Any]]]:
    """Run a crew function the way the Hub does and return its result and the cards it produced."""
    set_deps(deps)
    try:
        job = CrewJob(crew=crew_key, job=job_ref, input={}, who={"name": "Jane Doe"}, kind="crew_job")
        return await collect_cards(fn, job)
    finally:
        set_deps(None)


def ask_for_service_reports(deps: Deps) -> Deps:
    """Put every made-up client on the list for the written service report, and nobody for a test sheet."""
    rows = [
        ReportRequest.model_validate(
            {
                "ID": n,
                "Level": "client",
                "CustomerID": n,
                "Document": "Service report",
                "When": "Every visit",
                "AddedOn": BASE_DAY,
            }
        )
        for n in range(518, 527)
    ]
    deps.ledger.fill_report_list(rows)
    return deps
