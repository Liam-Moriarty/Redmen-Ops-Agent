"""The Hub agent: the Captain, the six crews and the six regular looks, declared in the Hub kit's words.

Nothing here writes anywhere or takes files. The kit's own check (`python -m redadair_hub_agent.check
redmen_ops.app:build --finders`) proves it.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from redadair_hub_agent import HubAgent, captain, crew, look

from redmen_ops.captain.agent import build_captain
from redmen_ops.crews import (
    client_notice,
    field_notes,
    job_board,
    scheduling,
    service_report,
    visit_watch,
)
from redmen_ops.rules import load_rules
from redmen_ops.settings import get_settings

LOOKS: list[tuple[str, str, Callable[..., Any]]] = [
    ("visit-watch", "changes to booked visits", visit_watch.find),
    ("client-notice", "visits that need an email to the client", client_notice.find),
    ("field-notes", "new notes from site", field_notes.find),
    ("service-report", "visits marked completed", service_report.find),
    ("job-board", "the start of the day", job_board.find),
    ("scheduling", "jobs waiting for a technician", scheduling.find),
]


# The Hub allows one agent per key and never frees the key of an agent it removed, so a key cannot be
# reused once its agent is removed. "redmen-ops-dev" was removed in the Hub on 11 Dec 2026, so dev uses
# "redmen-ops-devs" (Fernando). "redmen-ops" was removed in the Hub on 15 Dec 2026, so production (main) and
# a run by hand use "redmen-ops-main".
HUB_KEYS = {
    "dev": "redmen-ops-devs",
    "stage": "redmen-ops-stage",
    "test": "redmen-ops-test",
}  # test: a walk-through on made-up records
MAIN_KEY = "redmen-ops-main"


def hub_identity(environment: str) -> tuple[str, str]:
    """The key and name the Hub knows this agent by. Dev and stage get their own; production (main) and a
    run by hand use MAIN_KEY, shown as "Redmen Ops"."""
    if environment in HUB_KEYS:
        return HUB_KEYS[environment], f"Redmen Ops ({environment})"
    return MAIN_KEY, "Redmen Ops"


def build(captain_agent: Any = None) -> HubAgent:
    """Assemble the Hub agent. Pass a stand-in chat agent in tests; by default the real Captain is built."""
    settings = get_settings()
    rules = load_rules()
    agent = captain_agent if captain_agent is not None else build_captain()
    key, name = hub_identity(settings.environment)
    return HubAgent(
        captain=captain(
            agent,
            key=key,
            name=name,
            department=settings.department,
            leads=list(settings.leads),
            description=(
                "Follows jobs and technician visits, and drafts the client emails, "
                "test sheet emails and service reports for staff to send."
            ),
        ),
        crews=[
            crew(
                visit_watch.run,
                key="visit-watch",
                name="Visit watch crew",
                job="Shows each change to a visit",
                input={"job": "the visit and what changed"},
            ),
            crew(
                client_notice.run,
                key="client-notice",
                name="Client notice crew",
                job="Drafts an email to the client for staff to send",
                input={"job": "the visit and which email"},
                on_decision=client_notice.on_decision,
            ),
            crew(
                field_notes.run,
                key="field-notes",
                name="Field notes crew",
                job="Collects the technician's note, photos, signatures and test form",
                input={"job": "the visit"},
            ),
            crew(
                service_report.run,
                key="service-report",
                name="Service report crew",
                job="Checks a completed visit, then drafts the test sheet email or the service report",
                input={"job": "the visit"},
                on_decision=service_report.on_decision,
            ),
            crew(
                job_board.run,
                key="job-board",
                name="Job board crew",
                job="Shows the jobs, where each is up to, and which still need a technician",
                input={"job": "the board, the jobs to schedule, or one job"},
            ),
            crew(
                scheduling.run,
                key="scheduling",
                name="Scheduling crew",
                job="Proposes a technician and a day for each new job; staff book it",
                input={"job": "the job"},
            ),
        ],
        looks=[look(k, every_minutes=rules.look_minutes, what=w, find=f) for k, w, f in LOOKS],
        data=[
            (
                "Simpro",
                "jobs, schedules, technicians, technician statuses, work notes, photos, signatures",
                "read",
                "to follow each visit",
            ),
            ("Redadair Forms", "the technician's test form", "read", "for the service report"),
        ],
        writes=[],
        accept_files=False,
        compaction=True,
        version=settings.version,
    )
