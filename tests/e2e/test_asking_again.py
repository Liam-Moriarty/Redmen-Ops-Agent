"""The Hub never starts a failed item again. Staff see a "Could not finish" card and ask the Captain, whose
`ask_crew` sends a new reference to the crew. These tests play that path once for each kind that can be asked
for: a failed run, the card, the Captain's request, then the crew run with what the Captain asked for."""

from __future__ import annotations

import json
from collections.abc import Iterator
from typing import Any

import pytest
from helpers import (
    BASE_DAY,
    ask_for_service_reports,
    assert_only_a_failure_card,
    deps_at,
    hub_collection,
    run_crew,
)

from redmen_ops.captain.tools import ask_crew
from redmen_ops.crews import client_notice, service_report
from redmen_ops.deps import Deps, set_deps
from redmen_ops.drafting.review_loop import ModelUnavailable


class Writer:
    """The model stand-in for the report writer: down until `up` is set."""

    def __init__(self) -> None:
        self.up = False

    async def __call__(
        self, agent: Any, text: str, *, app_name: str, user_id: str = "hub", session_id: str = ""
    ) -> str:
        if not self.up:
            raise ModelUnavailable("down")
        return json.dumps(
            {"work_completed": "Replaced the faulty detector.", "still_to_do": "Nothing further."}
        )


@pytest.fixture(autouse=True)
def _runners() -> Iterator[None]:
    yield
    service_report.set_runner(None)
    client_notice.set_runner(None)


async def asked(deps: Deps, crew: str, visit: int, what: str) -> str:
    """What the Captain's tool asks the Hub to start, as the Hub would hand it to the crew."""
    set_deps(deps)
    try:
        with hub_collection() as out:
            result = await ask_crew(crew, visit, what)
    finally:
        set_deps(None)
    assert result.get("asked") is True, result
    (request,) = out.crew_requests
    assert request["crew"] == crew
    return str(request["job"])


def broken(*_a: object, **_k: object) -> str:
    raise ValueError("x")


@pytest.mark.parametrize(
    ("sid", "what", "hhmm"),
    [(48217, "visit_notice", "08:45"), (48213, "on_the_way", "08:45")],
)
async def test_a_failed_notice_is_drafted_when_staff_ask_again(
    monkeypatch: pytest.MonkeyPatch, sid: int, what: str, hhmm: str
) -> None:
    deps = deps_at(hhmm)
    if what == "on_the_way":
        deps.ledger.set_approval(sid, "approved", "Jane Doe")  # "on the way" needs the client's approval
    monkeypatch.setattr(client_notice, "first_draft", broken)
    failed, cards = await run_crew(client_notice.run, f"{sid}:{what}", deps, "client-notice")
    assert failed.outcome == "failed"
    assert_only_a_failure_card(cards, sid)
    monkeypatch.undo()
    job = await asked(deps, "client-notice", sid, what)
    result, made = await run_crew(client_notice.run, job, deps, "client-notice")
    assert result.outcome == "needs_a_person", result.why
    assert made[-1]["id"] == f"{what}-{sid}"


async def test_a_failed_no_longer_on_the_way_is_drafted_when_staff_ask_again(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first = deps_at("08:00")  # 48214 set off at 07:50: the "on the way" draft exists
    assert (await run_crew(client_notice.run, "48214:on_the_way", first, "client-notice"))[0].outcome == (
        "needs_a_person"
    )
    later = deps_at("10:30", ledger=first.ledger)
    monkeypatch.setattr(client_notice, "first_draft", broken)
    failed, cards = await run_crew(client_notice.run, "48214:no_longer_on_the_way", later, "client-notice")
    assert failed.outcome == "failed"
    assert_only_a_failure_card(cards, 48214)
    monkeypatch.undo()
    job = await asked(later, "client-notice", 48214, "no_longer_on_the_way")
    result, made = await run_crew(client_notice.run, job, later, "client-notice")
    assert result.outcome == "needs_a_person", result.why
    assert made[-1]["id"] == "no_longer_on_the_way-48214"


async def test_a_failed_service_report_is_drafted_when_staff_ask_again() -> None:
    writer = Writer()
    service_report.set_runner(writer)
    deps = ask_for_service_reports(deps_at("16:00", day=BASE_DAY))
    failed, cards = await run_crew(service_report.run, "48213:completed", deps, "service-report")
    assert failed.outcome == "failed"
    assert_only_a_failure_card(cards, 48213)
    writer.up = True
    job = await asked(deps, "service-report", 48213, "service_report")
    result, made = await run_crew(service_report.run, job, deps, "service-report")
    assert result.outcome == "needs_a_person", result.why
    assert made[-1]["id"] == "service_report-48213"
