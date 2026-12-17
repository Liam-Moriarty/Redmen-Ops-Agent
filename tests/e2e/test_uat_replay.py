"""A replay of 20 November 2024 through the Simpro UAT reader, over a fake server with made-up records.

The crews run as the Hub's looks would run them (see test_made_up_day.py), at 07:00, 15:52, 16:30 and 20:00.
No model is reached and nothing is sent. What it proves: the UAT reader feeds the crews without a change to
them, no contact detail or key reaches a card, and an unknown status raises nothing.
"""

from __future__ import annotations

import base64
import json
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from tempfile import mkdtemp
from typing import Any

import pytest
from helpers import run_crew
from helpers_uat import KEY, URL, FakeMcp, uat_answers
from pydantic import SecretStr

from redmen_ops.clock import SYDNEY
from redmen_ops.crews import client_notice, field_notes, scheduling, service_report, visit_watch
from redmen_ops.deps import Deps, set_deps
from redmen_ops.domain.report_request_models import ReportRequest
from redmen_ops.gateways.fixture_report_list import NoReportList
from redmen_ops.gateways.fixture_whiteboard import NoWhiteboard
from redmen_ops.gateways.mcp_client import ALLOWED_TOOLS, McpReader
from redmen_ops.gateways.uat_simpro import UatForms, UatSimpro
from redmen_ops.guardrails.redact import contains_email, contains_phone
from redmen_ops.rules import load_rules
from redmen_ops.store.ledger import Ledger

CREWS: dict[str, Any] = {
    "visit_watch": visit_watch,
    "client_notice": client_notice,
    "field_notes": field_notes,
    "service_report": service_report,
    "scheduling": scheduling,
}
REPLAY = date(2024, 11, 20)
TIMES = ["07:00", "15:52", "16:30", "20:00"]


class HandClock:
    def __init__(self) -> None:
        self.at = "07:00"

    def now(self) -> datetime:
        hour, minute = self.at.split(":")
        return datetime(REPLAY.year, REPLAY.month, REPLAY.day, int(hour), int(minute), tzinfo=SYDNEY)


class NoModel:
    """The model is never needed in a replay with no contact on file and no test form; count if it is."""

    def __init__(self) -> None:
        self.calls = 0

    async def __call__(self, agent: Any, text: str, **_: Any) -> str:
        self.calls += 1
        return (
            "PASS"
            if agent.name.endswith("checker")
            else json.dumps({"work_completed": "x", "still_to_do": "y"})
        )


@dataclass
class Replay:
    deps: Deps
    clock: HandClock
    fake: FakeMcp
    model: NoModel
    seen: dict[str, set[str]] = field(default_factory=lambda: {k: set() for k in CREWS})
    cards: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    outcomes: dict[str, list[tuple[str, str, str]]] = field(default_factory=dict)

    def all_cards(self) -> list[dict[str, Any]]:
        return [c for t in TIMES for c in self.cards.get(t, [])]


async def look(replay: Replay, hhmm: str) -> None:
    replay.clock.at = hhmm
    cards: list[dict[str, Any]] = []
    outcomes: list[tuple[str, str, str]] = []
    for key, crew in CREWS.items():
        set_deps(replay.deps)
        try:
            items = await crew.find()
        finally:
            set_deps(None)
        for item in items:
            if item["job"] in replay.seen[key]:
                continue
            replay.seen[key].add(item["job"])
            result, made = await run_crew(crew.run, item["job"], replay.deps, key)
            outcomes.append((key, item["job"], result.outcome))
            cards.extend(made)
    replay.cards[hhmm] = cards
    replay.outcomes[hhmm] = outcomes


@pytest.fixture(autouse=True)
def _restore_runners() -> Iterator[None]:
    yield
    client_notice.set_runner(None)
    service_report.set_runner(None)


_played: Replay | None = None


async def the_replay() -> Replay:
    global _played
    if _played is None:
        clock = HandClock()
        fake = FakeMcp(uat_answers)
        mcp = McpReader(URL, SecretStr(KEY), 1, transport=fake)
        deps = Deps(
            simpro=UatSimpro(mcp, clock, REPLAY, max_visits=10),
            forms=UatForms(),
            ledger=Ledger(Path(mkdtemp()) / "ledger.sqlite3"),
            clock=clock,
            rules=load_rules(),
            whiteboard=NoWhiteboard(),
            reports=NoReportList(),
        )
        # nobody is on the list in a replay: staff put this visit on it
        deps.ledger.fill_report_list(
            [
                ReportRequest.model_validate(
                    {
                        "ID": 1,
                        "Level": "visit",
                        "CustomerID": 0,
                        "VisitID": 408846,
                        "Document": "Service report",
                        "When": "This visit only",
                        "AddedOn": "2024-11-20",
                    }
                )
            ]
        )
        model = NoModel()
        client_notice.set_runner(model)
        service_report.set_runner(model)
        replay = Replay(deps, clock, fake, model)
        for hhmm in TIMES:
            await look(replay, hhmm)
        _played = replay
    return _played


def ids(cards: list[dict[str, Any]]) -> list[str]:
    return [c["id"] for c in cards]


def every_text(card: dict[str, Any]) -> str:
    files = " ".join(base64.b64decode(f["b64"]).decode() for f in card.get("files") or [])
    return json.dumps(card) + " " + files


KEPT = [408846, 408850, 408860, 408861, 408880, 408890]  # the job visits of 20 and 21 November


async def test_0700_a_progress_card_for_each_visit_and_no_call_cards() -> None:
    replay = await the_replay()
    seen = ids(replay.cards["07:00"])
    assert sorted(int(i.split("-")[1]) for i in seen if i.startswith("visit-")) == KEPT
    assert not [i for i in seen if i.startswith("call-")]  # every job gets a notice, never a call card
    assert not [i for i in seen if i.startswith(("visit_notice-", "schedule-"))]
    # a visit after the replay day is due its notice, but the replay reads no client email: staff are told
    assert [i for i in seen if i.startswith("no-email-")] == ["no-email-408890"]


async def test_1552_a_late_on_the_way_status_gets_no_draft() -> None:
    replay = await the_replay()
    seen = ids(replay.cards["15:52"])
    # 408850 set off at 07:40; by the 15:52 look that status is far too old for an "on the way" email
    assert "info-408850" in seen and not [c for c in replay.all_cards() if c["id"].startswith("on_the_way-")]
    assert ("client_notice", "408850:on_the_way", "done") in replay.outcomes["15:52"]
    # the first visit of 408846 only shows its arrival: the note and signature come later
    assert ("visit_watch", "408846:onsite", "done") in replay.outcomes["15:52"]
    assert not [o for o in replay.outcomes["15:52"] if o[1].startswith("408846:") and o[1] != "408846:onsite"]


async def test_a_shared_job_reports_each_technician_apart() -> None:
    replay = await the_replay()
    outcomes = [o[1] for t in TIMES for o in replay.outcomes[t]]
    assert "408860:completed" in outcomes and "408861:completed" not in outcomes  # only one pressed Completed
    assert "notes-408860" in ids(replay.all_cards()) and "notes-408861" in ids(replay.all_cards())


async def test_a_completed_visit_with_something_missing_gets_no_report() -> None:
    replay = await the_replay()
    # no customer signature on 408846, no test form in a replay: staff are told what is missing
    assert ("service_report", "408846:completed", "needs_a_person") in replay.outcomes["16:30"]
    assert "check-408846" in ids(replay.cards["16:30"])
    assert not [c for c in replay.all_cards() if c["id"].startswith("service_report-")]
    assert replay.model.calls == 0


async def test_2000_an_unknown_status_raises_nothing() -> None:
    replay = await the_replay()
    # 408846 pressed "End Of Day" at 17:02: it passes through as a record and starts no crew
    assert replay.outcomes["20:00"] == [] and replay.cards["20:00"] == []


async def test_no_card_holds_a_contact_detail_or_the_key() -> None:
    replay = await the_replay()
    for card in replay.all_cards():
        text = every_text(card)
        assert not contains_email(text) and not contains_phone(text), card["id"]
        assert KEY not in text and "Made Up Street" not in text and "slow to pay" not in text


async def test_with_no_whiteboard_list_the_schedule_card_says_skills_were_not_checked() -> None:
    """A replay has no Whiteboard list: the Scheduling crew falls back to availability only and says so. It
    never says nobody qualifies because the list is missing. A fresh reader keeps the shared replay as is."""
    clock = HandClock()
    deps = Deps(
        simpro=UatSimpro(
            McpReader(URL, SecretStr(KEY), 1, transport=FakeMcp(uat_answers)), clock, REPLAY, 10
        ),
        forms=UatForms(),
        ledger=Ledger(Path(mkdtemp()) / "ledger.sqlite3"),
        clock=clock,
        rules=load_rules(),
        whiteboard=NoWhiteboard(),
        reports=NoReportList(),
    )
    # the sprinkler test needs a skill; staff answered "Different date" on its client's reply
    result, made = await run_crew(scheduling.run, "reschedule:417526:2024-11-25", deps, "scheduling")
    assert result.outcome == "done"
    (card,) = made
    assert card["id"] == "schedule-417526" and card["title"] != "Schedule this job by hand"
    facts = {f["label"]: f["value"] for f in card["facts"]}
    assert facts["Skills, certificate and licence"] == "not checked (no list)"
    assert "skills, certificate or licence" not in json.dumps(card)
    assert facts["Not checked yet"] == "Tools and gear"


async def test_no_run_failed_and_only_the_four_reads_were_called() -> None:
    replay = await the_replay()
    assert not [o for t in TIMES for o in replay.outcomes[t] if o[2] not in ("done", "needs_a_person")]
    assert not [c for c in replay.all_cards() if c["id"].startswith("stopped-")]
    assert replay.fake.tools_called() <= ALLOWED_TOOLS
    assert replay.fake.count("simprouat_list_schedules") == 1
