"""Client notice crew: drafts the four emails to a client. It never sends anything: staff send by hand.

The first draft is a fixed template and makes no model call. The model is used only when staff press
"Needs changes", and the checklist still decides what is allowed.
"""

from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Any

from redadair_hub_agent import CrewJob, CrewResult, Decision, run_adk, step

from redmen_ops.cards import closed_card, draft_card, info_card, stopped_card
from redmen_ops.clock import SYDNEY
from redmen_ops.deps import Deps, get_deps
from redmen_ops.domain.job_ref import BadJobRef, DraftKind, EventKind, JobRef
from redmen_ops.domain.visit import Visit
from redmen_ops.drafting.notice_checklist import check_notice
from redmen_ops.drafting.notice_templates import first_draft, notice_facts
from redmen_ops.drafting.review_loop import AdkRunner, ModelUnavailable, review
from redmen_ops.guardrails.redact import redact
from redmen_ops.guardrails.untrusted import clean_text
from redmen_ops.logging_config import get_logger
from redmen_ops.store.ledger import Draft
from redmen_ops.watch.assemble import assemble_visit
from redmen_ops.watch.events import detect_events, find_for

log = get_logger(__name__)

KINDS = frozenset(
    {
        DraftKind.VISIT_NOTICE.value,
        DraftKind.ON_THE_WAY.value,
        DraftKind.NO_LONGER_ON_THE_WAY.value,
        DraftKind.VISIT_MOVED.value,
    }
)
_CARD = re.compile(r"(visit_notice|on_the_way|no_longer_on_the_way|visit_moved)-(\d{1,10})")
_WHO_MAX = 80
_NOTE_MAX = 600
NO_EMAIL_CHECK = {
    "label": "Check",
    "value": "No email address on file for the site contact",
    "tone": "warn",
}
_FAILED = "Something went wrong drafting this email. Nothing was changed."

_runner: AdkRunner = run_adk


def set_runner(runner: AdkRunner | None) -> None:
    """Replace the model runner (tests). None puts the real one back."""
    global _runner
    _runner = run_adk if runner is None else runner


def _ref_text(event_kind: EventKind, schedule_id: int, day: date | None) -> str:
    if event_kind is EventKind.ASSIGNED:
        return f"{schedule_id}:visit_notice"
    if event_kind is EventKind.TRAVELLING:
        return f"{schedule_id}:on_the_way"
    if event_kind is EventKind.STOPPED:
        return f"{schedule_id}:no_longer_on_the_way"
    return f"{schedule_id}:visit_moved:{day.isoformat() if day else ''}"


async def find() -> list[dict[str, str]]:
    kinds = {EventKind.ASSIGNED, EventKind.TRAVELLING, EventKind.STOPPED, EventKind.MOVED}
    return await find_for(kinds, lambda e: _ref_text(e.kind, e.schedule_id, e.day))


def _extra_facts(visit: Visit) -> list[dict[str, str]]:
    return [] if visit.has_contact_email else [dict(NO_EMAIL_CHECK)]


async def _draft_and_post(
    deps: Deps,
    visit: Visit,
    kind: DraftKind,
    new_day: date | None = None,
    old_day: date | None = None,
    extra: list[dict[str, str]] | None = None,
) -> None:
    text = first_draft(kind, visit, deps.rules, new_day, old_day)
    facts = notice_facts(kind, visit, new_day, old_day)
    problems = check_notice(text, facts)
    passed = problems == []
    draft_id = deps.ledger.save_draft(visit.schedule.id, kind.value, text, passed, problems)
    draft_card(visit, kind, draft_id, text, passed, problems, [*_extra_facts(visit), *(extra or [])])


def _clock(when: Any) -> str:
    return str(when.astimezone(SYDNEY).strftime("%H:%M"))


async def run(job: CrewJob) -> CrewResult:
    try:
        ref = JobRef.parse(job.job)
        if ref.what not in KINDS:
            raise BadJobRef("not a notice")
    except BadJobRef:
        return CrewResult("failed", "That is not a visit this crew knows.")
    kind = DraftKind(ref.what)
    claimed: tuple[Deps, int, str] | None = None
    try:
        step("Reading the visit")
        deps = get_deps()
        sid = ref.schedule_id
        visit = await assemble_visit(sid, deps)
        if visit is None:
            stopped_card("This visit is no longer booked", "It may have been cancelled or moved.", job.job)
            return CrewResult("done", "The visit is no longer booked.")

        extra: list[dict[str, str]] = []
        new_day: date | None = None
        old_day: date | None = None

        if kind is DraftKind.VISIT_NOTICE:
            if not deps.ledger.claim(sid, kind.value):
                return CrewResult("done", "The visit notice for this visit was already drafted.")
            claimed = (deps, sid, kind.value)
            done_text = "A visit notice is ready to check."
        elif kind is DraftKind.ON_THE_WAY:
            events = await detect_events(deps)
            event = next(
                (e for e in events if e.kind is EventKind.TRAVELLING and e.schedule_id == sid),
                None,
            )
            if event is None:
                return CrewResult("done", "The technician has not set off.")
            stopped = any(
                e.kind is EventKind.STOPPED and e.schedule_id == sid and e.occurred_at > event.occurred_at
                for e in events
            )
            limit = timedelta(minutes=deps.rules.stale_status_minutes)
            if stopped or deps.clock.now() - event.occurred_at > limit:
                set_off = _clock(event.occurred_at)
                why = (
                    f"The technician set off at {set_off} and is no longer on the way."
                    if stopped
                    else f"The technician set off at {set_off}, which is more than "
                    f'{deps.rules.stale_status_minutes} minutes ago, so an "on the way" email '
                    "would no longer be true."
                )
                if deps.ledger.claim(sid, kind.value):
                    claimed = (deps, sid, kind.value)  # given back unless the card is posted
                    info_card(visit, f'No "on the way" email: {visit.site_name}', why)
                    claimed = None
                return CrewResult("done", 'No "on the way" email was drafted: the status is too old.')
            if not deps.ledger.claim(sid, kind.value):
                return CrewResult("done", 'The "on the way" email for this visit was already drafted.')
            claimed = (deps, sid, kind.value)
            extra.append({"label": "Set off", "value": _clock(event.occurred_at), "tone": "info"})
            done_text = 'An "on the way" email is ready to check.'
        elif kind is DraftKind.NO_LONGER_ON_THE_WAY:
            if deps.ledger.latest_draft(sid, DraftKind.ON_THE_WAY.value) is None:
                return CrewResult(
                    "done",
                    'No "on the way" email was drafted for this visit, so there is nothing to correct.',
                )
            if not deps.ledger.claim(sid, kind.value):
                return CrewResult("done", 'The "no longer on the way" email was already drafted.')
            claimed = (deps, sid, kind.value)
            done_text = 'A "no longer on the way" email is ready to check.'
        else:
            new_day = ref.day
            old_day = deps.ledger.first_seen_day(sid, visit.visit_day)
            if new_day is None or old_day == new_day:
                return CrewResult("done", "The visit day did not change.")
            if not deps.ledger.claim(sid, kind.value):
                return CrewResult("done", 'The "visit moved" email for this visit was already drafted.')
            claimed = (deps, sid, kind.value)
            done_text = 'A "visit moved" email is ready to check.'

        await _draft_and_post(deps, visit, kind, new_day, old_day, extra)
        claimed = None
        return CrewResult("needs_a_person", done_text, fingerprint=job.job)
    except Exception as error:
        log.error("client notice failed: %s: %s", type(error).__name__, redact(str(error))[:300])
        return CrewResult("failed", _FAILED)
    finally:
        if claimed is not None:  # also on cancellation: nothing was posted, so let a later look retry
            claimed[0].ledger.release(claimed[1], claimed[2])


def _who(d: Decision) -> str:
    name = d.who.get("name", "staff") if isinstance(d.who, dict) else "staff"
    return str(name)[:_WHO_MAX] or "staff"


def _days(deps: Deps, visit: Visit, kind: DraftKind) -> tuple[date | None, date | None]:
    if kind is not DraftKind.VISIT_MOVED:
        return None, None
    return visit.visit_day, deps.ledger.first_seen_day(visit.schedule.id, visit.visit_day)


async def on_decision(d: Decision) -> CrewResult:
    match = _CARD.fullmatch(d.card) if isinstance(d.card, str) else None
    if match is None:
        return CrewResult("failed", "That card is not one of this crew's drafts.")
    kind, sid = DraftKind(match.group(1)), int(match.group(2))
    try:
        deps = get_deps()
        draft = deps.ledger.latest_draft(sid, kind.value)
        if draft is None:
            return CrewResult("failed", "That draft no longer exists.")
        if draft.status != "waiting":
            return CrewResult("done", "This draft was already closed.")
        who = _who(d)
        if d.decision == "good":
            deps.ledger.set_draft_status(draft.id, "good", who)
            visit = await assemble_visit(sid, deps)
            if visit is not None:
                closed_card(
                    visit,
                    kind,
                    "Approved",
                    "Next",
                    "Staff send this email by hand. Nothing was sent by Redmen Ops.",
                    draft.text,
                )
            return CrewResult("done", "Marked as good. Staff send it by hand.")
        if d.decision == "not_needed":
            deps.ledger.set_draft_status(draft.id, "not_needed", who)
            visit = await assemble_visit(sid, deps)
            if visit is not None:
                reason = redact(clean_text(str((d.value or {}).get("note", "")), _NOTE_MAX)).strip()
                closed_card(visit, kind, "Not needed", "Why", reason or "No reason given")
            return CrewResult("done", "Closed as not needed.")
        if d.decision == "changes":
            return await _changes(d, deps, kind, sid, draft)
        return CrewResult("done", "Noted.")
    except Exception as error:
        log.error("client notice decision failed: %s: %s", type(error).__name__, redact(str(error))[:300])
        return CrewResult("failed", "Something went wrong with this answer. Nothing was changed.")


async def _changes(d: Decision, deps: Deps, kind: DraftKind, sid: int, draft: Draft) -> CrewResult:
    note = str((d.value or {}).get("note", ""))
    if not note.strip():
        return CrewResult("failed", "Please say what should change.")
    visit = await assemble_visit(sid, deps)
    if visit is None:
        return CrewResult("failed", "This visit is no longer booked. The earlier draft is unchanged.")
    new_day, old_day = _days(deps, visit, kind)
    facts = notice_facts(kind, visit, new_day, old_day)
    step("Changing the wording")
    try:
        outcome = await review(
            kind.value,
            draft.text,
            facts,
            checklist=lambda t: check_notice(t, facts),
            staff_note=note,
            runner=_runner,
        )
    except ModelUnavailable:
        return CrewResult(
            "failed", "The wording could not be changed just now. The earlier draft is unchanged."
        )
    draft_id = deps.ledger.save_draft(sid, kind.value, outcome.text, outcome.passed, outcome.problems)
    applied = outcome.staff_note_applied is True
    note_fact = (
        {"label": "Staff note", "value": "Applied", "tone": "info"}
        if applied
        else {"label": "Staff note", "value": "Could not be applied within the rules", "tone": "warn"}
    )
    extra = [*_extra_facts(visit), note_fact]
    draft_card(visit, kind, draft_id, outcome.text, outcome.passed, outcome.problems, extra)
    if applied:
        return CrewResult("needs_a_person", "The draft was changed. Please check it again.")
    return CrewResult(
        "needs_a_person", "The note could not be applied within the rules. The draft is unchanged."
    )
