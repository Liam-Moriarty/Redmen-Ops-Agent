"""Client notice crew: drafts the four emails to a client. It never sends anything: staff send by hand.

The first draft is a fixed template and makes no model call. The model is used only when staff press
"Needs changes", and the checklist still decides what is allowed.

The visit notice follows the notice timing (`watch/notice_timing.py`): every booked visit gets one, and its
item appears on the day the notice should go out.

The client's reply (agentic notice flow): once staff mark a notice as sent, a "Waiting for the client" card
takes the pasted reply; the crew reads it (one model call, checked in code) and staff press the outcome. The
reading never changes anything by itself. No approval, no "on the way" email; urgent jobs need no approval.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import date, timedelta

from redadair_hub_agent import CrewJob, CrewResult, Decision, step

from redmen_ops.cards import (
    approved_card,
    call_ahead_card,
    do_not_book_card,
    draft_card,
    info_card,
    no_approval_card,
    no_email_card,
    reading_card,
    stopped_card,
    waiting_card,
)
from redmen_ops.clock import SYDNEY, hhmm
from redmen_ops.crews.common import (
    ANSWER_FAILED,
    NO_EMAIL_CHECK,
    Revision,
    RunnerHolder,
    answer_draft,
    cleaned_note,
    log_failure,
    match_card,
    tell_staff_it_failed,
    who_name,
)
from redmen_ops.crews.scheduling import nobody_text, propose_for_new_date
from redmen_ops.deps import Deps, get_deps
from redmen_ops.domain.job_ref import (
    BOOKED_EARLIER,
    CALL_AHEAD,
    NO_APPROVAL,
    BadJobRef,
    DraftKind,
    EventKind,
    JobRef,
)
from redmen_ops.domain.simpro_models import Job, Schedule
from redmen_ops.domain.visit import Visit
from redmen_ops.drafting.notice_checklist import check_notice
from redmen_ops.drafting.notice_templates import first_draft, format_day, notice_facts
from redmen_ops.drafting.reply_reader import clean_reply, read_reply
from redmen_ops.logging_config import get_logger
from redmen_ops.store.ledger import Draft
from redmen_ops.watch.approval import needs_warning
from redmen_ops.watch.assemble import assemble_visit
from redmen_ops.watch.availability import Proposal
from redmen_ops.watch.events import VisitEvent, detect_events, find_for
from redmen_ops.watch.notes import call_request_line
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
_CARD = re.compile(r"(visit_notice|on_the_way|no_longer_on_the_way|visit_moved|ask_why|declined)-(\d{1,10})")
_WAITING = re.compile(r"waiting-(\d{1,10})-(\d{1,4})")
_REPLY = re.compile(r"reply-(\d{1,10})-(\d{1,4})")
URGENT = "Urgent job: no approval needed"
URGENT_BY = "urgent job"  # who "approved" an urgent visit, in the ledger
NOT_APPROVED_WHY = "The technician set off, but the client has not approved this visit."
NEWER = "A newer notice was sent. Use the latest card."
ANSWERED = "This reply was already answered."
_SENT_NEXT = "Staff send this email by hand. Nothing was sent by Redmen Ops."
_REASON_LINE = re.compile(r'^Reason given by the client: "(.*)"$', re.MULTILINE)
NO_EMAIL = "no_email"  # staff were told the client has no email address on file
NO_EMAIL_BY = "no email on file"  # who opened the approval wait of a visit whose notice could not be drafted
_NEEDS_AN_EMAIL = frozenset({DraftKind.VISIT_NOTICE, DraftKind.ON_THE_WAY, DraftKind.VISIT_MOVED})
_FAILED = "Something went wrong drafting this email. Nothing was changed."
_EARLIER_WHY = "Booked before Redmen Ops was connected"
KEY = "client-notice"
FIRST_LOOK = "first_look_notice"  # the first look offered this visit's notice, so the Hub only noted it

_runner = RunnerHolder()
set_runner = _runner.set  # replace the model runner (tests); None puts the real one back


def plan_for(schedule: Schedule, job: Job, deps: Deps) -> NoticePlan:
    """When this visit's notice goes out. The one rule, used by the look and by the run."""
    today = deps.clock.now().astimezone(SYDNEY).date()
    seen = deps.ledger.booked_seen_on(schedule.id, today)
    return plan_notice(job.date_issued, seen, schedule.date, today, deps.rules.notice)


def notice_plan(visit: Visit, deps: Deps) -> NoticePlan:
    return plan_for(visit.schedule, visit.job, deps)


def _warn_now(deps: Deps, schedule: Schedule, job: Job) -> bool:
    """The client has not approved and the visit is near. One rule for the look and the run."""
    today = deps.clock.now().astimezone(SYDNEY).date()
    state = deps.ledger.get_approval(schedule.id)
    return needs_warning(schedule.date, today, state, deps.rules.is_urgent(job), deps.rules)


async def _plans(deps: Deps) -> tuple[dict[int, NoticeWhen], list[int]]:
    """The notice plan of every booked visit in the watch window, by visit number, and the visits
    whose client has not approved with the visit near."""
    plans: dict[int, NoticeWhen] = {}
    warn: list[int] = []
    for event in await detect_events(deps):
        if event.kind is not EventKind.ASSIGNED or event.schedule_id in plans:
            continue
        schedule = await deps.simpro.get_schedule(event.schedule_id)
        job = await deps.simpro.get_job(schedule.job_id) if schedule is not None else None
        if schedule is not None and job is not None:
            plans[event.schedule_id] = plan_for(schedule, job, deps).when
            if _warn_now(deps, schedule, job):
                warn.append(event.schedule_id)
    return plans, warn


def _ref_text(event: VisitEvent, plans: dict[int, NoticeWhen]) -> str:
    sid = event.schedule_id
    if event.kind is EventKind.ASSIGNED:
        when = plans.get(sid)
        if when is NoticeWhen.SEND:
            return f"{sid}:{DraftKind.VISIT_NOTICE.value}"
        return ""  # not yet: the notice day has not come
    if event.kind is EventKind.TRAVELLING:
        return f"{sid}:on_the_way"
    if event.kind is EventKind.STOPPED:
        return f"{sid}:no_longer_on_the_way"
    return f"{sid}:visit_moved:{event.day.isoformat() if event.day else ''}"


def _booked_earlier(plans: dict[int, NoticeWhen], deps: Deps) -> list[dict[str, str]]:
    """Visits the first look offered whose notice is not done yet, under their own reference: the Hub only
    noted them. A visit due later has its own `visit_notice` item; offered twice, its second run would end
    without a card and the Hub would tell staff so."""
    items = []
    for sid, when in sorted(plans.items()):
        if when is not NoticeWhen.SEND or not deps.ledger.is_claimed(sid, FIRST_LOOK):
            continue
        if not deps.ledger.is_claimed(sid, DraftKind.VISIT_NOTICE.value):
            items.append({"job": f"{sid}:{BOOKED_EARLIER}", "why": _EARLIER_WHY})
    return items


def _worth_offering(event: VisitEvent, deps: Deps) -> bool:
    """False for a correction of an email that was never drafted, or whose newest notice already names the
    day: the run would end without a card, and the Hub posts a card of its own for that."""
    sid = event.schedule_id
    if event.kind is EventKind.STOPPED:
        return deps.ledger.latest_draft(sid, DraftKind.ON_THE_WAY.value) is not None
    if event.kind is EventKind.MOVED:
        latest = deps.ledger.latest_draft(sid, DraftKind.VISIT_NOTICE.value)
        return latest is not None and (latest.day != event.day or deps.ledger.pending_new_date(sid))
    return True


async def find() -> list[dict[str, str]]:
    deps = get_deps()
    plans, warn = await _plans(deps)
    kinds = {EventKind.ASSIGNED, EventKind.TRAVELLING, EventKind.STOPPED, EventKind.MOVED}

    def to_what(event: VisitEvent) -> str:
        return _ref_text(event, plans) if _worth_offering(event, deps) else ""

    items = [i for i in await find_for(kinds, to_what) if i["job"]]
    if deps.ledger.earlier_finds(KEY) > 0:  # never on the first read: see _booked_earlier
        items.extend(_booked_earlier(plans, deps))
    else:
        for sid, when in plans.items():
            if when is NoticeWhen.SEND:
                deps.ledger.claim(sid, FIRST_LOOK)
    items.extend(
        {"job": f"{sid}:{NO_APPROVAL}", "why": "No approval from the client yet"}
        for sid in warn
        if not deps.ledger.is_claimed(sid, NO_APPROVAL)
    )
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
    *,
    reason: str | None = None,
    round_: int = 1,
) -> None:
    text = first_draft(kind, visit, deps.rules, new_day, old_day, reason)
    facts = notice_facts(kind, visit, new_day, old_day, reason)
    problems = check_notice(text, facts)
    passed = problems == []
    deps.ledger.save_draft(
        visit.schedule.id, kind.value, text, passed, problems, round_, day=_named_day(visit, kind)
    )
    draft_card(visit, kind, text, passed, problems, [*_extra_facts(visit), *(extra or [])])


def _named_day(visit: Visit, kind: DraftKind) -> date | None:
    """The visit day a visit notice names, kept with the draft; None for the other kinds."""
    return visit.visit_day if kind is DraftKind.VISIT_NOTICE else None


def _old_day(deps: Deps, sid: int, visit_day: date) -> date:
    """The day the client was last told: the day of the newest visit notice staff marked as sent, else the
    first day Redmen Ops saw the visit on (no notice sent, or one saved before notices kept their day)."""
    first = deps.ledger.first_seen_day(sid, visit_day)
    return deps.ledger.latest_notice_day(sid) or first


def _urgent_fact() -> dict[str, str]:
    return {"label": "Approval", "value": URGENT, "tone": "info"}


def _call_card_once(deps: Deps, visit: Visit) -> None:
    """The "Call before going" card, once per visit, when the notes ask for a call."""
    line = call_request_line(visit, deps.rules.notice)
    if line is not None:
        _post_once(deps, visit.schedule.id, CALL_AHEAD, lambda: call_ahead_card(visit, line))


def _approved(deps: Deps, visit: Visit) -> bool:
    """An "on the way" email may be drafted: the client approved, or the job is urgent."""
    return deps.rules.is_urgent(visit.job) or deps.ledger.get_approval(visit.schedule.id) == "approved"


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


def _waiting_once(
    deps: Deps, visit: Visit, round_: int, *, phone_only: bool, asked_for: date | None = None
) -> bool:
    """Post a round's "Waiting for the client" card once (one per round). A card with every button may
    still follow a phone-only one, once. A failed post gives the round back."""
    sid = visit.schedule.id
    if not deps.ledger.claim_waiting_card(sid, round_, phone_only=phone_only):
        return False
    try:
        waiting_card(visit, round_, phone_only=phone_only, asked_for=asked_for)
    except BaseException:
        deps.ledger.release_waiting_card(sid, round_)
        raise
    return True


def _wait_without_a_notice(deps: Deps, visit: Visit, round_: int, who: str) -> None:
    """No notice went out by email for this round (no email on file, or staff marked it not needed): the
    visit still waits for the client, and staff can always record an answer given by phone (no approval,
    no visit). Urgent jobs never wait. An answer already given is never undone."""
    if deps.rules.is_urgent(visit.job) or round_ != deps.ledger.current_round(visit.schedule.id):
        return
    state = deps.ledger.get_approval(visit.schedule.id)
    if state is None and round_ == 1:
        _waiting_once(deps, visit, round_, phone_only=True)
        deps.ledger.set_approval(visit.schedule.id, "waiting", who)
    elif state == "waiting":
        _waiting_once(deps, visit, round_, phone_only=True)


def _no_email(deps: Deps, visit: Visit, kind: DraftKind) -> CrewResult | None:
    """Edge case 7 (agreed 10 Dec 2026): with no email address on file, nothing is drafted and staff are told
    straight away, once per visit, so they can phone the client or fix the address. None: one is on file."""
    if visit.has_contact_email or kind not in _NEEDS_AN_EMAIL:
        return None
    _post_once(deps, visit.schedule.id, NO_EMAIL, lambda: no_email_card(visit, kind))
    return CrewResult("done", "No email was drafted: there is no email address on file for the client.")


async def _warn_staff(sid: int, ref: str) -> CrewResult:
    """Tell staff, once per visit, the client has not approved. The look is never trusted: checked again."""
    visit: Visit | None = None
    try:
        deps = get_deps()
        visit = await assemble_visit(sid, deps)
        if visit is None:
            return CrewResult("done", "The visit is no longer booked.")
        if not _warn_now(deps, visit.schedule, visit.job):
            return CrewResult("done", "No warning is needed for this visit.")
        found = visit
        if _post_once(deps, sid, NO_APPROVAL, lambda: no_approval_card(found)):
            return CrewResult("done", "Staff were told the client has not approved.")
        return CrewResult("done", "Staff were already told for this visit.")
    except Exception as error:
        log_failure(log, "client notice", error)
        if visit is not None:
            tell_staff_it_failed(visit, ref, log)
        return CrewResult("failed", _FAILED)


async def run(job: CrewJob) -> CrewResult:
    try:
        ref = JobRef.parse(job.job)
        if ref.what == NO_APPROVAL:
            return await _warn_staff(ref.schedule_id, job.job)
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
        round_ = 1
        urgent = False

        if earlier and visit.statuses:  # the technician has already set off: a notice would be too late
            return CrewResult("done", "The visit is already under way, so no visit notice was drafted.")
        if kind is DraftKind.VISIT_NOTICE:
            when = notice_plan(visit, deps).when  # checked again: the day in a look is never trusted
            if when is NoticeWhen.WAIT:
                return CrewResult("done", "The visit notice is not due yet.")
            if when is NoticeWhen.PASSED:
                return CrewResult("done", "The visit day has come, so no visit notice was drafted.")
            if not deps.ledger.claim(sid, kind.value):
                return CrewResult("done", "The visit notice for this visit was already drafted.")
            claimed = (deps, sid, kind.value)
            urgent = deps.rules.is_urgent(visit.job)
            if urgent:
                extra.append(_urgent_fact())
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
            if not _approved(deps, visit):  # no approval, no visit: staff are told once, nothing is drafted
                title = f'No "on the way" email: {visit.site_name}'
                _post_once(deps, sid, kind.value, lambda: info_card(visit, title, NOT_APPROVED_WHY))
                return CrewResult("done", 'No "on the way" email was drafted: the client has not approved.')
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
            old_day = _old_day(deps, sid, visit.visit_day)
            pending = deps.ledger.pending_new_date(sid)  # the client asked for a date: its notice is due
            if old_day == new_day and not pending:
                return CrewResult("done", "The visit day did not change.")
            latest = deps.ledger.latest_draft(sid, DraftKind.VISIT_NOTICE.value)
            if latest is None:
                # rule 3 (confirmed by Fernando, 10 Dec 2026): nothing to correct when no notice was drafted
                return CrewResult(
                    "done", 'No "visit moved" email: the client was never sent a notice for this visit.'
                )
            if pending:
                # the client asked for this date: the round's new notice replaces a "visit moved" email
                kind, new_day, old_day = DraftKind.VISIT_NOTICE, None, None
                round_ = deps.ledger.current_round(sid)
                done_text = "A new visit notice for the new day is ready to check."
            elif latest.round > 1 and format_day(visit.visit_day) in latest.text:
                return CrewResult("done", "The client's newest notice already names this day.")
            else:
                if not deps.ledger.claim(sid, kind.value):
                    return CrewResult("done", 'The "visit moved" email for this visit was already drafted.')
                claimed = (deps, sid, kind.value)
                done_text = 'A "visit moved" email is ready to check.'

        no_email = _no_email(deps, visit, kind)
        if no_email is None:
            await _draft_and_post(deps, visit, kind, new_day, old_day, extra, round_=round_)
            claimed = None
        elif kind is DraftKind.VISIT_NOTICE:  # no notice can go out: staff record the answer by phone
            _wait_without_a_notice(deps, visit, round_, NO_EMAIL_BY)
        if urgent:  # no approval wait, with or without an email: the visit goes ahead, and the call card
            deps.ledger.set_approval(sid, "approved", URGENT_BY)  # comes now if the notes ask
            _call_card_once(deps, visit)
        if no_email is not None:
            return no_email  # the email's own claim is given back below: staff can ask again later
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
    return visit.visit_day, _old_day(deps, visit.schedule.id, visit.visit_day)


async def _answer_draft_card(d: Decision) -> CrewResult:
    match = match_card(_CARD, d.card)
    if match is None:
        return CrewResult("failed", "That card is not one of this crew's drafts.")
    kind, sid = DraftKind(match.group(1)), int(match.group(2))

    def plan(deps: Deps, visit: Visit) -> Revision:
        new_day, old_day = _days(deps, visit, kind)
        reason = _declined_reason(deps, sid) if kind is DraftKind.DECLINED else None
        facts = notice_facts(kind, visit, new_day, old_day, reason)
        return Revision(facts, lambda t: check_notice(t, facts), _extra_facts(visit))

    return await answer_draft(
        d,
        kind,
        sid,
        load_visit=lambda deps, sid: assemble_visit(sid, deps),
        next_text=lambda deps, visit: _next_text(deps, visit, kind),
        plan=plan,
        runner=_runner,
        log=log,
        label="client notice decision",
        after_good=_after_good(who_name(d)),
        after_not_needed=_after_not_needed(who_name(d)),
    )


async def on_decision(d: Decision) -> CrewResult:
    waiting = match_card(_WAITING, d.card)
    if waiting is not None:
        return await _answer_reply_card(d, int(waiting.group(1)), int(waiting.group(2)), on_waiting=True)
    reply = match_card(_REPLY, d.card)
    if reply is not None:
        return await _answer_reply_card(d, int(reply.group(1)), int(reply.group(2)), on_waiting=False)
    return await _answer_draft_card(d)


def _next_text(deps: Deps, visit: Visit, kind: DraftKind) -> str:
    if kind is DraftKind.DECLINED:
        return "Push the job to complete in Simpro and send this email."
    if kind is DraftKind.ASK_WHY:
        return "Staff send this email or phone the client. Nothing was sent by Redmen Ops."
    if kind is DraftKind.VISIT_NOTICE and deps.rules.is_urgent(visit.job):
        return f"{_SENT_NEXT} {URGENT}."
    return _SENT_NEXT


def _declined_reason(deps: Deps, sid: int) -> str | None:
    """The client's reason as the declined draft quotes it, so a changed draft keeps the same quote."""
    draft = deps.ledger.latest_draft(sid, DraftKind.DECLINED.value)
    found = _REASON_LINE.search(draft.text) if draft is not None else None
    return found.group(1) if found else None


def _after_good(who: str) -> Callable[[Deps, Visit, Draft], None]:
    """Once staff mark a visit notice or a "why" email as sent, the visit waits for the client's answer.

    Urgent jobs never wait. A draft from an older round posts nothing: a newer notice has replaced it."""

    def after(deps: Deps, visit: Visit, draft: Draft) -> None:
        sid = visit.schedule.id
        if draft.kind not in (DraftKind.VISIT_NOTICE.value, DraftKind.ASK_WHY.value):
            return
        if deps.rules.is_urgent(visit.job) or draft.round != deps.ledger.current_round(sid):
            return
        state = deps.ledger.get_approval(sid)
        if draft.kind == DraftKind.ASK_WHY.value:
            if state == "waiting":  # a new card for the client's answer to the "why" email
                waiting_card(visit, draft.round)
            return
        if state is None and draft.round == 1:
            deps.ledger.set_approval(sid, "waiting", who)
        elif state != "waiting":
            return  # the client's answer already came another way
        _waiting_once(deps, visit, draft.round, phone_only=False)  # one per round

    return after


def _after_not_needed(who: str) -> Callable[[Deps, Visit, Draft], None]:
    """Staff closed a visit notice or a "why" email as not needed (they phoned the client, say). Approval
    stays open, so staff can still record the client's answer (controller ruling 11)."""

    def after(deps: Deps, visit: Visit, draft: Draft) -> None:
        sid = visit.schedule.id
        if draft.kind == DraftKind.VISIT_NOTICE.value:
            _wait_without_a_notice(deps, visit, draft.round, who)
        elif draft.kind == DraftKind.ASK_WHY.value:
            if deps.rules.is_urgent(visit.job) or draft.round != deps.ledger.current_round(sid):
                return
            if deps.ledger.get_approval(sid) == "waiting":  # the notice went out: every button
                waiting_card(visit, draft.round)

    return after


# ---- the client's reply: the "Waiting for the client" card and the reading card ----
#
# Order on every button: draft and post the cards first, then change the ledger state, then record the
# answer. A failure part way changes nothing, so staff can press the same button again. Nothing in between
# awaits, so a second press can never slip in after the guard.

_REPLY_FAILED_WHY = "Something went wrong, so nothing was changed. Press the same button again."


async def _answer_reply_card(d: Decision, sid: int, round_: int, *, on_waiting: bool) -> CrewResult:
    """Only the current round's cards are answered, and only while the visit waits for the client.

    The pasted reply is never logged: only its cleaned, redacted text is saved, read and shown."""
    visit: Visit | None = None
    try:
        deps = get_deps()
        visit = await assemble_visit(sid, deps)
        if visit is None:
            return CrewResult("failed", "This visit is no longer booked. Nothing was changed.")
        if round_ != deps.ledger.current_round(sid):
            return CrewResult("done", NEWER)
        state = deps.ledger.get_approval(sid)
        if state is None:
            return CrewResult("failed", "This visit is not waiting for the client. Nothing was changed.")
        if state != "waiting" or deps.ledger.reply_answered(sid, round_):
            return CrewResult("done", ANSWERED)
        if on_waiting:
            return await _on_waiting(d, deps, visit, round_)
        return await _on_reading(d, deps, visit, round_)
    except Exception as error:
        log_failure(log, "client reply", error)
        if visit is not None:
            try:
                stopped_card(
                    f"Could not finish: {visit.site_name}",
                    _REPLY_FAILED_WHY,
                    f"{sid}:{DraftKind.VISIT_NOTICE.value}",
                    visit.job.id,
                )
            except Exception as second:
                log_failure(log, "telling staff about a failure", second)
        return CrewResult("failed", ANSWER_FAILED)


def _field(d: Decision, key: str) -> str:
    fields = (d.value or {}).get("fields")
    value = fields.get(key) if isinstance(fields, dict) else None
    return value if isinstance(value, str) else ""


async def _on_waiting(d: Decision, deps: Deps, visit: Visit, round_: int) -> CrewResult:
    sid = visit.schedule.id
    if d.decision == "replied":
        text = clean_reply(_field(d, "reply"), deps.rules.notice).strip()
        if not text:
            return CrewResult("failed", "Please paste the client's reply.")
        step("Reading the client's reply")
        today = deps.clock.now().astimezone(SYDNEY).date()
        reading = await read_reply(text, today, deps.rules, runner=_runner.current)
        reading_card(visit, round_, reading, text)
        deps.ledger.save_reply(sid, round_, text, reason=reading.reason)  # the quote checked in code
        return CrewResult("needs_a_person", "The client's reply was read. Staff choose the outcome.")
    if d.decision == "approved_by_phone":
        return _approve(deps, visit, round_, who_name(d))
    if d.decision == "declined_by_phone":
        return _decline(deps, visit, round_, who_name(d), cleaned_note(d) or None)
    return CrewResult("done", "Noted.")


def _asked_date(d: Decision, today: date) -> date | None:
    try:
        day = date.fromisoformat(_field(d, "new_date").strip())
    except ValueError:
        return None
    return day if day > today else None


def _post_draft(
    deps: Deps, visit: Visit, kind: DraftKind, reason: str | None = None
) -> tuple[str, bool, list[str]]:
    """Build, check and post a draft card. The caller saves the draft once everything else has worked."""
    text = first_draft(kind, visit, deps.rules, reason=reason)
    facts = notice_facts(kind, visit, reason=reason)
    problems = check_notice(text, facts)
    draft_card(visit, kind, text, problems == [], problems, _extra_facts(visit))
    return text, problems == [], problems


def _save(deps: Deps, sid: int, kind: DraftKind, draft: tuple[str, bool, list[str]], round_: int) -> None:
    text, passed, problems = draft
    deps.ledger.save_draft(sid, kind.value, text, passed, problems, round_)


async def _on_reading(d: Decision, deps: Deps, visit: Visit, round_: int) -> CrewResult:
    sid = visit.schedule.id
    who = who_name(d)
    if d.decision == "not_clear":  # nothing changes: a clearer reply can be pasted later
        waiting_card(visit, round_)
        return CrewResult("done", "Nothing was changed. Paste a clearer reply when it comes.")
    if d.decision == "ask_why":  # the round stays open: the client's answer is pasted on a new waiting card
        if deps.ledger.latest_draft(sid, DraftKind.ASK_WHY.value, round_) is not None:
            return CrewResult("done", 'A "why" email was already drafted for this notice.')
        _save(deps, sid, DraftKind.ASK_WHY, _post_draft(deps, visit, DraftKind.ASK_WHY), round_)
        return CrewResult("needs_a_person", 'A "why" email is ready to check.')
    if d.decision == "approved":
        return _approve(deps, visit, round_, who)
    if d.decision == "declined":
        return _decline(deps, visit, round_, who, deps.ledger.latest_reason(sid, round_))
    if d.decision == "new_date":
        asked_for = _asked_date(d, deps.clock.now().astimezone(SYDNEY).date())
        if asked_for is None:
            return CrewResult("failed", "Please pick the date the client asked for, after today.")
        # the Hub drops crew requests made on a decision, so the proposal is made here, with the press
        proposal = await propose_for_new_date(deps, visit.job.id, asked_for)
        if proposal is None:
            return CrewResult("failed", "This job was not found. Nothing was changed.")
        # the new round's card comes at once, so an answer by phone can be recorded before any move
        _waiting_once(deps, visit, round_ + 1, phone_only=False, asked_for=asked_for)
        deps.ledger.start_round(sid, "new_date")
        deps.ledger.release(sid, NO_APPROVAL)  # a new round can be warned about again
        deps.ledger.set_approval(sid, "waiting", who)
        deps.ledger.answer_reply(sid, round_)
        return CrewResult(
            "done",
            _proposed_text(proposal),
        )
    if d.decision == "more_notice":  # the same visit day, a new notice in a new round
        text, passed, problems = _post_draft(deps, visit, DraftKind.VISIT_NOTICE)
        deps.ledger.start_round_with_draft(  # one write: no round is left half started
            sid, "more_notice", DraftKind.VISIT_NOTICE.value, text, passed, problems, day=visit.visit_day
        )
        deps.ledger.release(sid, NO_APPROVAL)  # a new round can be warned about again
        deps.ledger.set_approval(sid, "waiting", who)
        deps.ledger.answer_reply(sid, round_)
        return CrewResult("needs_a_person", "A new visit notice for the same day is ready to check.")
    return CrewResult("done", "Noted.")


def _proposed_text(proposal: Proposal) -> str:
    if proposal.day is None:
        return (
            f"{nobody_text(proposal)} Schedule the job by hand in Simpro; "
            "once it is booked, a new notice is drafted."
        )
    return (
        "A technician is proposed for the date the client asked for. "
        "Once staff book it in Simpro, a new notice is drafted."
    )


def _approve(deps: Deps, visit: Visit, round_: int, who: str) -> CrewResult:
    approved_card(visit)
    _call_card_once(deps, visit)
    deps.ledger.set_approval(visit.schedule.id, "approved", who)
    deps.ledger.answer_reply(visit.schedule.id, round_)
    return CrewResult("done", "Approved. Lock the job in Simpro.")


def _decline(deps: Deps, visit: Visit, round_: int, who: str, reason: str | None) -> CrewResult:
    """`reason` is the reading's checked quote or the staff note; None gives "No reason given"."""
    draft = _post_draft(deps, visit, DraftKind.DECLINED, reason)
    if deps.ledger.asked_for_new_date(visit.schedule.id):
        do_not_book_card(visit)  # takes the place of the open proposal
    _save(deps, visit.schedule.id, DraftKind.DECLINED, draft, round_)
    deps.ledger.set_approval(visit.schedule.id, "declined", who)
    deps.ledger.answer_reply(visit.schedule.id, round_)
    return CrewResult("needs_a_person", "The email to the KAM and the CEA is ready to check.")
