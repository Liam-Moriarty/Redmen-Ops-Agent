"""Reads 20 November 2024 through the real Simpro UAT server and plays the crews over it, shapes and counts only.

UAT clients are real: this prints counts and card kinds, never a record, a name, a note or a card's text.
The window is narrowed to the replay day and the day before, and five visits a day, to stay far below the
server's daily call limit (about 40 calls). No model is reached: the two drafting crews get a stand-in.
"""

from __future__ import annotations

import base64
import json
import os
from collections import Counter
from datetime import date, datetime
from pathlib import Path
from tempfile import mkdtemp
from typing import Any

from helpers import run_crew
from pydantic import SecretStr

from redmen_ops.clock import SYDNEY
from redmen_ops.crews import client_notice, field_notes, scheduling, service_report, visit_watch
from redmen_ops.deps import Deps, set_deps
from redmen_ops.gateways.fixture_whiteboard import NoWhiteboard
from redmen_ops.gateways.mcp_client import ALLOWED_TOOLS, McpReader
from redmen_ops.gateways.uat_simpro import UatForms, UatSimpro
from redmen_ops.guardrails.redact import contains_email, contains_phone
from redmen_ops.rules import load_rules
from redmen_ops.store.ledger import Ledger
from redmen_ops.watch.events import clear_event_cache

REPLAY = date(2024, 11, 20)
MAX_VISITS = 5
TIMES = ["07:00", "12:00", "17:00", "21:00"]
CREWS: dict[str, Any] = {
    "visit_watch": visit_watch,
    "client_notice": client_notice,
    "field_notes": field_notes,
    "service_report": service_report,
    "scheduling": scheduling,
}


class CountingMcp(McpReader):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.tools: Counter[str] = Counter()

    async def call(self, tool: str, **arguments: object) -> dict[str, Any]:
        self.tools[tool] += 1
        return await super().call(tool, **arguments)


class NarrowUat(UatSimpro):
    """The replay day and the day before only, to keep the call count small."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._last_day = REPLAY


class HandClock:
    def __init__(self) -> None:
        self.at = "07:00"

    def now(self) -> datetime:
        hour, minute = self.at.split(":")
        return datetime(REPLAY.year, REPLAY.month, REPLAY.day, int(hour), int(minute), tzinfo=SYDNEY)


class StandInModel:
    calls = 0

    async def __call__(self, agent: Any, text: str, **_: Any) -> str:
        StandInModel.calls += 1
        if agent.name.endswith("checker"):
            return "PASS"
        return json.dumps({"work_completed": "Work done.", "still_to_do": "Nothing further."})


def _prefix(card_id: str) -> str:
    return card_id.rsplit("-", 1)[0]


async def test_a_live_replay_of_20_november_2024() -> None:
    mcp = CountingMcp(
        os.environ["SIMPRO_UAT_MCP_URL"],
        SecretStr(os.environ["SIMPRO_UAT_MCP_KEY"]),
        int(os.environ.get("REDMEN_OPS_UAT_COMPANY", "1")),
    )
    clock = HandClock()
    simpro = NarrowUat(mcp, clock, REPLAY, MAX_VISITS)
    deps = Deps(
        simpro, UatForms(), Ledger(Path(mkdtemp()) / "ledger.sqlite3"), clock, load_rules(), NoWhiteboard()
    )

    # shapes: the visits of the day, their jobs and sites translate, and the timeline gives statuses
    clock.at = "23:59"
    visits = await simpro.list_schedules(REPLAY, REPLAY)
    assert 1 <= len(visits) <= MAX_VISITS and all(v.type == "job" for v in visits)
    statuses = await simpro.list_mobile_status(datetime(2024, 11, 20, tzinfo=SYDNEY))
    with_note = with_tech_signature = with_customer_signature = 0
    for visit in visits:
        job = await simpro.get_job(visit.job_id)
        assert job is not None and job.site_contact is None and job.customer_contact is None
        assert await simpro.get_site(job.site.id) is not None
        order = await simpro.get_work_order(visit)
        with_note += bool(order and order.description_notes)
        signed = await simpro.get_signatures(visit.id)
        with_tech_signature += bool(signed and signed.technician)
        with_customer_signature += bool(signed and signed.client)
    assert statuses, "no status was rebuilt from the timelines"

    # the crews over the replay, as the Hub's looks would run them
    client_notice.set_runner(StandInModel())
    service_report.set_runner(StandInModel())
    seen: dict[str, set[str]] = {k: set() for k in CREWS}
    cards: Counter[str] = Counter()
    outcomes: Counter[str] = Counter()
    leaks = 0
    try:
        for hhmm in TIMES:
            clock.at = hhmm
            clear_event_cache()
            for key, crew in CREWS.items():
                set_deps(deps)
                try:
                    items = await crew.find()
                finally:
                    set_deps(None)
                for item in items:
                    if item["job"] in seen[key]:
                        continue
                    seen[key].add(item["job"])
                    result, made = await run_crew(crew.run, item["job"], deps, key)
                    outcomes[f"{key}:{result.outcome}"] += 1
                    for card in made:
                        cards[_prefix(card["id"])] += 1
                        text = json.dumps(card) + " ".join(
                            base64.b64decode(f["b64"]).decode() for f in card.get("files") or []
                        )
                        leaks += contains_email(text) or contains_phone(text)
    finally:
        client_notice.set_runner(None)
        service_report.set_runner(None)

    print()
    print("visits kept on the day:", len(visits))
    print("statuses:", dict(Counter(s.status_name for s in statuses)))
    print(
        "visits with a work note:",
        with_note,
        "| technician signed:",
        with_tech_signature,
        "| customer signed:",
        with_customer_signature,
    )
    print("cards by kind:", dict(sorted(cards.items())))
    print("crew outcomes:", dict(sorted(outcomes.items())))
    print("model stand-in calls:", StandInModel.calls)
    print("server calls:", dict(mcp.tools), "total", sum(mcp.tools.values()))
    print("cards with a contact detail:", leaks)
    assert set(mcp.tools) <= ALLOWED_TOOLS
    assert leaks == 0
    assert sum(mcp.tools.values()) < 150
