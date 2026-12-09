"""Client notice crew: drafts the four emails to a client. It never sends anything: staff send by hand.

The first draft is a fixed template and makes no model call. The model is used only when staff press
"Needs changes", and the checklist still decides what is allowed.

The visit notice follows the notice timing (`watch/notice_timing.py`): its item appears on the day the notice
should go out. Too late for a notice, staff get a "call before going" card instead. A "no notices" line in the
site's public notes or the job description stops the notice; its card shows the line and lets staff draft the
notice anyway.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import date, timedelta

from redadair_hub_agent import CrewJob, CrewResult, Decision, step

from redmen_ops.cards import (
    DRAFT_ANYWAY,
    call_ahead_card,
    draft_card,
    info_card,
    no_email_card,
    no_notices_card,
    stopped_card,
)
from redmen_ops.clock import SYDNEY, hhmm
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
from redmen_ops.domain.job_ref import (
    BOOKED_EARLIER,
    CALL_AHEAD,
    CALL_EARLIER,
    BadJobRef,
    DraftKind,
    EventKind,
    JobRef,
)
from redmen_ops.domain.simpro_models import Job, Schedule
from redmen_ops.domain.visit import Visit
from redmen_ops.drafting.notice_checklist import check_notice
from redmen_ops.drafting.notice_templates import first_draft, notice_facts
from redmen_ops.logging_config import get_logger
from redmen_ops.watch.assemble import assemble_visit
from redmen_ops.watch.events import VisitEvent, detect_events, find_for
from redmen_ops.watch.notes import call_request_line, no_notice_line
from redmen_ops.watch.notice_timing import NoticePlan, NoticeWhen, plan_notice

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
_NO_NOTICES_CARD = re.compile(r"no-notices-(\d{1,10})")
NO_NOTICES = "no_notices"  # the "no notices" card was posted for this visit
NOTICES_WANTED = "notices_wanted"  # staff pressed "Draft the notice anyway"
NO_EMAIL = "no_email"  # staff were told the client has no email address on file
_NEEDS_AN_EMAIL = frozenset({DraftKind.VISIT_NOTICE, DraftKind.ON_THE_WAY, DraftKind.VISIT_MOVED})
_FAILED = "Something went wrong drafting this email. Nothing was changed."
_EARLIER_WHY = "Booked before Redmen Ops was connected"
KEY = "client-notice"

_runner = RunnerHolder()
set_runner = _runner.set  # replace the model runner (tests); None puts the real one back


def plan_for(schedule: Schedule, job: Job, deps: Deps) -> NoticePlan:
    """When this visit's notice goes out. The one rule, used by the look and by the run."""
    today = deps.clock.now().astimezone(SYDNEY).date()
    seen = deps.ledger.booked_seen_on(schedule.id, today)
    return plan_notice(job.date_issued, seen, schedule.date, today, deps.rules.notice)


def notice_plan(visit: Visit, deps: Deps) -> NoticePlan:
    return plan_for(visit.schedule, visit.job, deps)


async def _plans(deps: Deps) -> dict[int, NoticeWhen]:
    """The notice plan of every booked visit in the watch window, by visit number."""
    plans: dict[int, NoticeWhen] = {}
    for event in await detect_events(deps):
        if event.kind is not EventKind.ASSIGNED or event.schedule_id in plans:
            continue
        schedule = await deps.simpro.get_schedule(event.schedule_id)
        job = await deps.simpro.get_job(schedule.job_id) if schedule is not None else None
        if schedule is not None and job is not None:
            plans[event.schedule_id] = plan_for(schedule, job, deps).when
    return plans


def _ref_text(event: VisitEvent, plans: dict[int, NoticeWhen]) -> str:
    sid = event.schedule_id
    if event.kind is EventKind.ASSIGNED:
        when = plans.get(sid)
        if when is NoticeWhen.SEND:
            return f"{sid}:{DraftKind.VISIT_NOTICE.value}"
        if when is NoticeWhen.TOO_LATE:
            return f"{sid}:{CALL_AHEAD}"
        return ""  # not yet: the notice day has not come
    if event.kind is EventKind.TRAVELLING:
        return f"{sid}:on_the_way"
    if event.kind is EventKind.STOPPED:
        return f"{sid}:no_longer_on_the_way"
    return f"{sid}:visit_moved:{event.day.isoformat() if event.day else ''}"


def _booked_earlier(plans: dict[int, NoticeWhen], deps: Deps) -> list[dict[str, str]]:
    """Booked visits whose notice (or call card) is due and not done yet, under their own reference. The Hub
    only notes what its first look finds, so a visit booked before Redmen Ops was connected never gets it."""
    items = []
    for sid, when in sorted(plans.items()):
        if when is NoticeWhen.SEND and not deps.ledger.is_claimed(sid, DraftKind.VISIT_NOTICE.value):
            items.append({"job": f"{sid}:{BOOKED_EARLIER}", "why": _EARLIER_WHY})
        elif when is NoticeWhen.TOO_LATE and not deps.ledger.is_claimed(sid, CALL_AHEAD):
            items.append({"job": f"{sid}:{CALL_EARLIER}", "why": _EARLIER_WHY})
    return items


async def find() -> list[dict[str, str]]:
    deps = get_deps()
    plans = await _plans(deps)
    kinds = {EventKind.ASSIGNED, EventKind.TRAVELLING, EventKind.STOPPED, EventKind.MOVED}
    items = [i for i in await find_for(kinds, lambda e: _ref_text(e, plans)) if i["job"]]
    if deps.ledger.earlier_finds(KEY) > 0:  # never on the first read: see _booked_earlier
        items.extend(_booked_earlier(plans, deps))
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


def _no_notices(visit: Visit, deps: Deps) -> str | None:
    """The notes line saying the client wants no notices, unless staff asked for the notice anyway."""
    if deps.ledger.is_claimed(visit.schedule.id, NOTICES_WANTED):
        return None
    return no_notice_line(visit, deps.rules.notice)


def _post_once(deps: Deps, sid: int, claim: str, post: Callable[[], None]) -> bool:
    """Post a card once per visit: False if it was already posted. A failed post gives the claim back."""
    if not deps.ledger.claim(sid, claim):
        return False
    try:
        post()
    except BaseException:
        deps.ledger.release(sid, claim)
        raise
    return True


def _call_card(deps: Deps, visit: Visit) -> CrewResult:
    line = call_request_line(visit, deps.rules.notice)
    if not _post_once(deps, visit.schedule.id, CALL_AHEAD, lambda: call_ahead_card(visit, line)):
        return CrewResult("done", "Staff were already told to call before going.")
    return CrewResult("done", "It is too late for a notice email: staff are told to call before going.")


def _no_email(deps: Deps, visit: Visit, kind: DraftKind) -> CrewResult | None:
    """Edge case 7 (agreed 10 Dec 2026): with no email address on file, nothing is drafted and staff are told
    straight away, once per visit, so they can phone the client or fix the address. None: one is on file."""
    if visit.has_contact_email or kind not in _NEEDS_AN_EMAIL:
        return None
    _post_once(deps, visit.schedule.id, NO_EMAIL, lambda: no_email_card(visit, kind))
    return CrewResult("done", "No email was drafted: there is no email address on file for the client.")


def _no_notices_card(deps: Deps, visit: Visit, line: str) -> CrewResult:
    if not _post_once(deps, visit.schedule.id, NO_NOTICES, lambda: no_notices_card(visit, line)):
        return CrewResult("done", "Staff were already told the client asked for no notices.")
    return CrewResult("done", "No visit notice was drafted: the client asked for no notices.")


async def run(job: CrewJob) -> CrewResult:
    try:
        ref = JobRef.parse(job.job)
        if ref.what not in KINDS and ref.what not in (BOOKED_EARLIER, CALL_AHEAD, CALL_EARLIER):
            raise BadJobRef("not a notice")
    except BadJobRef:
        return CrewResult("failed", "That is not a visit this crew knows.")
    earlier = ref.what in (BOOKED_EARLIER, CALL_EARLIER)
    call = ref.what in (CALL_AHEAD, CALL_EARLIER)
    kind = DraftKind.VISIT_NOTICE if earlier or call else DraftKind(ref.what)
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
        if call:
            return _call_card(deps, visit)
        if kind is DraftKind.VISIT_NOTICE:
            when = notice_plan(visit, deps).when  # checked again: the day in a look is never trusted
            if when is NoticeWhen.WAIT:
                return CrewResult("done", "The visit notice is not due yet.")
            if when is NoticeWhen.TOO_LATE:
                return _call_card(deps, visit)
            line = _no_notices(visit, deps)
            if line is not None:
                return _no_notices_card(deps, visit, line)
            if not deps.ledger.claim(sid, kind.value):
                return CrewResult("done", "The visit notice for this visit was already drafted.")
            claimed = (deps, sid, kind.value)
            done_text = "A visit notice is ready to check."
        elif kind in (DraftKind.ON_THE_WAY, DraftKind.VISIT_MOVED) and _no_notices(visit, deps):
            # rule 3 (confirmed by Fernando, 10 Dec 2026): a client who wants no notices gets none of these
            return CrewResult("done", "No email: the client asked for no notices.")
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
            if deps.ledger.latest_draft(sid, DraftKind.VISIT_NOTICE.value) is None:
                # rule 3 (confirmed by Fernando, 10 Dec 2026): nothing to correct when no notice was drafted
                return CrewResult(
                    "done", 'No "visit moved" email: the client was never sent a notice for this visit.'
                )
            if not deps.ledger.claim(sid, kind.value):
                return CrewResult("done", 'The "visit moved" email for this visit was already drafted.')
            claimed = (deps, sid, kind.value)
            done_text = 'A "visit moved" email is ready to check.'

        no_email = _no_email(deps, visit, kind)
        if no_email is not None:
            return no_email  # the email's own claim is given back below: staff can ask again later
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


async def _draft_anyway(d: Decision, sid: int) -> CrewResult:
    """Staff pressed "Draft the notice anyway" on a "no notices" card: the notice is drafted as usual."""
    if d.decision != DRAFT_ANYWAY:
        return CrewResult("done", "Noted.")
    visit: Visit | None = None
    claimed: Deps | None = None
    try:
        deps = get_deps()
        visit = await assemble_visit(sid, deps)
        if visit is None:
            return CrewResult("done", "The visit is no longer booked.")
        deps.ledger.claim(sid, NOTICES_WANTED)  # kept: the client's other emails are drafted again too
        if not deps.ledger.claim(sid, DraftKind.VISIT_NOTICE.value):
            return CrewResult("done", "The visit notice for this visit was already drafted.")
        claimed = deps
        no_email = _no_email(deps, visit, DraftKind.VISIT_NOTICE)
        if no_email is not None:
            return no_email
        await _draft_and_post(deps, visit, DraftKind.VISIT_NOTICE)
        claimed = None
        return CrewResult("needs_a_person", "A visit notice is ready to check.")
    except Exception as error:
        log_failure(log, "client notice decision", error)
        tell_staff_it_failed(visit, d.job, log)
        return CrewResult("failed", _FAILED)
    finally:
        if claimed is not None:
            claimed.ledger.release(sid, DraftKind.VISIT_NOTICE.value)


async def on_decision(d: Decision) -> CrewResult:
    asked = match_card(_NO_NOTICES_CARD, d.card)
    if asked is not None:
        return await _draft_anyway(d, int(asked.group(1)))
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
