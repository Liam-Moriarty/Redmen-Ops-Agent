"""Client notice crew: drafts the four emails to a client. It never sends anything: staff send by hand.

The first draft is a fixed template and makes no model call. The model is used only when staff press
"Needs changes", and the checklist still decides what is allowed.
"""

from __future__ import annotations

import re
from datetime import date, timedelta

from redadair_hub_agent import CrewJob, CrewResult, Decision, step

from redmen_ops.cards import draft_card, info_card, stopped_card
from redmen_ops.clock import hhmm
from redmen_ops.crews.common import (
    NO_EMAIL_CHECK,
    Revision,
    RunnerHolder,
    answer_draft,
    log_failure,
    match_card,
    tell_staff_it_failed,
)
from redmen_ops.deps import Deps, get_deps
from redmen_ops.domain.job_ref import BOOKED_EARLIER, BadJobRef, DraftKind, EventKind, JobRef
from redmen_ops.domain.visit import Visit
from redmen_ops.drafting.notice_checklist import check_notice
from redmen_ops.drafting.notice_templates import first_draft, notice_facts
from redmen_ops.logging_config import get_logger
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
_FAILED = "Something went wrong drafting this email. Nothing was changed."
_EARLIER_WHY = "Booked before Redmen Ops was connected"
KEY = "client-notice"

_runner = RunnerHolder()
set_runner = _runner.set  # replace the model runner (tests); None puts the real one back


def _ref_text(event_kind: EventKind, schedule_id: int, day: date | None) -> str:
    if event_kind is EventKind.ASSIGNED:
        return f"{schedule_id}:visit_notice"
    if event_kind is EventKind.TRAVELLING:
        return f"{schedule_id}:on_the_way"
    if event_kind is EventKind.STOPPED:
        return f"{schedule_id}:no_longer_on_the_way"
    return f"{schedule_id}:visit_moved:{day.isoformat() if day else ''}"


async def _booked_earlier(deps: Deps) -> list[dict[str, str]]:
    """Booked visits that still have no visit notice, under their own reference. The Hub only notes what its
    first look finds, so a visit booked before Redmen Ops was connected would never get its notice."""
    return [
        {"job": f"{e.schedule_id}:{BOOKED_EARLIER}", "why": _EARLIER_WHY}
        for e in await detect_events(deps)
        if e.kind is EventKind.ASSIGNED
        and not deps.ledger.is_claimed(e.schedule_id, DraftKind.VISIT_NOTICE.value)
    ]


async def find() -> list[dict[str, str]]:
    kinds = {EventKind.ASSIGNED, EventKind.TRAVELLING, EventKind.STOPPED, EventKind.MOVED}
    items = await find_for(kinds, lambda e: _ref_text(e.kind, e.schedule_id, e.day))
    deps = get_deps()
    if deps.ledger.earlier_finds(KEY) > 0:  # never on the first read: see _booked_earlier
        items.extend(await _booked_earlier(deps))
    return items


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
    deps.ledger.save_draft(visit.schedule.id, kind.value, text, passed, problems)
    draft_card(visit, kind, text, passed, problems, [*_extra_facts(visit), *(extra or [])])


async def run(job: CrewJob) -> CrewResult:
    try:
        ref = JobRef.parse(job.job)
        if ref.what not in KINDS and ref.what != BOOKED_EARLIER:
            raise BadJobRef("not a notice")
    except BadJobRef:
        return CrewResult("failed", "That is not a visit this crew knows.")
    earlier = ref.what == BOOKED_EARLIER
    kind = DraftKind.VISIT_NOTICE if earlier else DraftKind(ref.what)
    claimed: tuple[Deps, int, str] | None = None
    visit: Visit | None = None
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

        if earlier and visit.statuses:  # the technician has already set off: a notice would be too late
            return CrewResult("done", "The visit is already under way, so no visit notice was drafted.")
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
                set_off = hhmm(event.occurred_at)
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
                reason = "the technician is no longer on the way" if stopped else "the status is too old"
                return CrewResult("done", f'No "on the way" email was drafted: {reason}.')
            if not deps.ledger.claim(sid, kind.value):
                return CrewResult("done", 'The "on the way" email for this visit was already drafted.')
            claimed = (deps, sid, kind.value)
            extra.append({"label": "Set off", "value": hhmm(event.occurred_at), "tone": "info"})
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
            if new_day != visit.visit_day:  # the day in a reference is checked against Simpro, not trusted
                return CrewResult("done", "The visit is not booked for that day.")
            old_day = deps.ledger.first_seen_day(sid, visit.visit_day)
            if old_day == new_day:
                return CrewResult("done", "The visit day did not change.")
            if not deps.ledger.claim(sid, kind.value):
                return CrewResult("done", 'The "visit moved" email for this visit was already drafted.')
            claimed = (deps, sid, kind.value)
            done_text = 'A "visit moved" email is ready to check.'

        await _draft_and_post(deps, visit, kind, new_day, old_day, extra)
        claimed = None
        return CrewResult("needs_a_person", done_text, fingerprint=job.job)
    except Exception as error:
        log_failure(log, "client notice", error)
        tell_staff_it_failed(visit, job.job, log)
        return CrewResult("failed", _FAILED)
    finally:
        if claimed is not None:  # also on cancellation: nothing was posted, so let a later look retry
            claimed[0].ledger.release(claimed[1], claimed[2])


def _days(deps: Deps, visit: Visit, kind: DraftKind) -> tuple[date | None, date | None]:
    if kind is not DraftKind.VISIT_MOVED:
        return None, None
    return visit.visit_day, deps.ledger.first_seen_day(visit.schedule.id, visit.visit_day)


async def on_decision(d: Decision) -> CrewResult:
    match = match_card(_CARD, d.card)
    if match is None:
        return CrewResult("failed", "That card is not one of this crew's drafts.")
    kind, sid = DraftKind(match.group(1)), int(match.group(2))

    def plan(deps: Deps, visit: Visit) -> Revision:
        new_day, old_day = _days(deps, visit, kind)
        facts = notice_facts(kind, visit, new_day, old_day)
        return Revision(facts, lambda t: check_notice(t, facts), _extra_facts(visit))

    return await answer_draft(
        d,
        kind,
        sid,
        load_visit=lambda deps, sid: assemble_visit(sid, deps),
        next_text="Staff send this email by hand. Nothing was sent by Redmen Ops.",
        plan=plan,
        runner=_runner,
        log=log,
        label="client notice decision",
    )
