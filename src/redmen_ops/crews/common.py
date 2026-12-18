"""What the crews that draft for staff share: reading a card id, naming who answered, logging a failure
without contact details, and the three answers every draft card has (good, changes, not needed)."""

from __future__ import annotations

import logging
import re
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, replace
from typing import Any

from redadair_hub_agent import CrewResult, Decision, run_adk, step

from redmen_ops.cards import closed_card, draft_card, stopped_card
from redmen_ops.deps import Deps, get_deps
from redmen_ops.domain.job_ref import DraftKind
from redmen_ops.domain.visit import Visit
from redmen_ops.drafting.common_rules import strip_old_header
from redmen_ops.drafting.review_loop import AdkRunner, ModelUnavailable, ReviewOutcome, review
from redmen_ops.guardrails.redact import redact
from redmen_ops.guardrails.untrusted import clean_text
from redmen_ops.store.ledger import Draft

WHO_MAX = 80
NOTE_MAX = 600
ANSWER_FAILED = "Something went wrong with this answer. Nothing was changed."
RUN_FAILED_WHY = "Something went wrong, so nothing was drafted. Ask Redmen Ops to draft it again."
NO_EMAIL_WARNING = "No email address on file for the site contact"
NO_EMAIL_CHECK = {"label": "Check", "value": NO_EMAIL_WARNING, "tone": "warn"}

LoadVisit = Callable[[Deps, int], Awaitable[Visit | None]]
AfterGood = Callable[[Deps, Visit, Draft], None]
Pictures = Sequence[tuple[str, bytes]]
NextText = str | Callable[[Deps, Visit], str]


class RunnerHolder:
    """The model runner a crew uses. Tests replace it; None puts the real one back."""

    def __init__(self) -> None:
        self.current: AdkRunner = run_adk

    def set(self, runner: AdkRunner | None) -> None:
        self.current = run_adk if runner is None else runner


@dataclass(frozen=True)
class Revision:
    """What a crew says about one draft that staff want changed."""

    facts: dict[str, str]
    checklist: Callable[[str], list[str]]
    extra_facts: Sequence[dict[str, Any]] = ()
    hold: bool = False  # True: whatever the review says, the draft is shown as a decision


Plan = Callable[[Deps, Visit], Revision]


def match_card(pattern: re.Pattern[str], card: object) -> re.Match[str] | None:
    return pattern.fullmatch(card) if isinstance(card, str) else None


def who_name(d: Decision) -> str:
    name = d.who.get("name", "staff") if isinstance(d.who, dict) else "staff"
    return str(name)[:WHO_MAX] or "staff"


def raw_note(d: Decision) -> str:
    return str((d.value or {}).get("note", ""))


def cleaned_note(d: Decision) -> str:
    """The staff note as it may be shown on a card: cleaned, then stripped of contact details."""
    return redact(clean_text(raw_note(d), NOTE_MAX)).strip()


def log_failure(log: logging.Logger, what: str, error: Exception) -> None:
    log.error("%s failed: %s: %s", what, type(error).__name__, redact(str(error))[:300])


def tell_staff_it_failed(visit: Visit | None, job: str, log: logging.Logger) -> None:
    """After a run or an answer that failed (the model was down or something broke): one stopped card, so
    staff know to ask again. The Hub never starts a failed item again by itself. Nothing when the visit is
    not known."""
    if visit is None:
        return
    try:
        stopped_card(f"Could not finish: {visit.site_name}", RUN_FAILED_WHY, job, visit.job.id)
    except Exception as error:
        log_failure(log, "telling staff about a failure", error)


def post_revision(
    deps: Deps,
    visit: Visit,
    kind: DraftKind,
    outcome: ReviewOutcome,
    extra_facts: Sequence[dict[str, Any]],
    round_: int = 1,
    pictures: Pictures = (),
) -> CrewResult:
    """Save the reviewed text as a new waiting draft of the same notice round, and post it under the same
    card id. A visit notice keeps the day it names (the visit's day, as the review's facts give it)."""
    day = visit.visit_day if kind is DraftKind.VISIT_NOTICE else None
    deps.ledger.save_draft(
        visit.schedule.id, kind.value, outcome.text, outcome.passed, outcome.problems, round_, day=day
    )
    applied = outcome.staff_note_applied is True
    note_fact = (
        {"label": "Staff note", "value": "Applied", "tone": "info"}
        if applied
        else {"label": "Staff note", "value": "Could not be applied within the rules", "tone": "warn"}
    )
    facts = [*extra_facts, note_fact]
    draft_card(visit, kind, outcome.text, outcome.passed, outcome.problems, facts, pictures)
    if applied:
        return CrewResult("needs_a_person", "The draft was changed. Please check it again.")
    return CrewResult(
        "needs_a_person", "The note could not be applied within the rules. The draft is unchanged."
    )


async def revise_draft(
    d: Decision,
    deps: Deps,
    draft: Draft,
    kind: DraftKind,
    visit: Visit | None,
    *,
    plan: Plan,
    runner: AdkRunner,
    log: logging.Logger,
    pictures: Callable[[], Pictures] = tuple,
) -> CrewResult:
    """Staff pressed "Needs changes": run the review with their note and post the new draft."""
    note = raw_note(d)
    if not note.strip():
        return CrewResult("failed", "Please say what should change.")
    if visit is None:
        return CrewResult("failed", "This visit is no longer booked. The earlier draft is unchanged.")
    revision = plan(deps, visit)
    step("Changing the wording")
    try:
        outcome = await review(
            kind.value,
            strip_old_header(draft.text),  # a draft saved before the line was removed still starts with it
            revision.facts,
            checklist=revision.checklist,
            staff_note=note,
            runner=runner,
        )
    except ModelUnavailable:
        tell_staff_it_failed(visit, f"{visit.schedule.id}:{kind.value}", log)
        return CrewResult(
            "failed", "The wording could not be changed just now. The earlier draft is unchanged."
        )
    if revision.hold:
        outcome = replace(outcome, passed=False)
    return post_revision(deps, visit, kind, outcome, revision.extra_facts, draft.round, pictures())


async def answer_draft(
    d: Decision,
    kind: DraftKind,
    sid: int,
    *,
    load_visit: LoadVisit,
    next_text: NextText,
    plan: Plan,
    runner: RunnerHolder,
    log: logging.Logger,
    label: str,
    after_good: AfterGood | None = None,
    after_not_needed: AfterGood | None = None,
    pictures: Callable[[], Pictures] = tuple,
) -> CrewResult:
    """Staff answer a draft card: good, needs changes, not needed. Only a waiting draft can be answered.

    `next_text` may depend on the visit. `after_good` runs once the draft is marked good and the visit is
    known; `after_not_needed` once it is closed as not needed and the visit is known. `pictures` gives the
    files that stay on the card beside the text; it is asked after `load_visit`."""
    visit: Visit | None = None
    try:
        deps = get_deps()
        draft = deps.ledger.latest_draft(sid, kind.value)
        if draft is None:
            return CrewResult("failed", "That draft no longer exists.")
        if draft.status != "waiting":
            return CrewResult("done", "This draft was already closed.")
        if d.decision not in ("good", "not_needed", "changes"):
            return CrewResult("done", "Noted.")
        who = who_name(d)
        visit = await load_visit(deps, sid)
        if d.decision == "good":
            deps.ledger.set_draft_status(draft.id, "good", who)
            if visit is not None:
                text = next_text if isinstance(next_text, str) else next_text(deps, visit)
                closed_card(visit, kind, "Ready to send", "Next", text, draft.text, pictures())
                if after_good is not None:
                    after_good(deps, visit, draft)
            return CrewResult("done", "Marked as good. Staff send it by hand.")
        if d.decision == "not_needed":
            deps.ledger.set_draft_status(draft.id, "not_needed", who)
            if visit is not None:
                closed_card(visit, kind, "Not needed", "Why", cleaned_note(d) or "No reason given")
                if after_not_needed is not None:
                    after_not_needed(deps, visit, draft)
            return CrewResult("done", "Closed as not needed.")
        return await revise_draft(
            d, deps, draft, kind, visit, plan=plan, runner=runner.current, log=log, pictures=pictures
        )
    except Exception as error:
        log_failure(log, label, error)
        tell_staff_it_failed(visit, f"{sid}:{kind.value}", log)
        return CrewResult("failed", ANSWER_FAILED)
