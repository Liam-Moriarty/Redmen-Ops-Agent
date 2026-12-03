"""Service report crew: when a visit is marked Completed it first checks the visit was really finished, then
drafts the report for the client. It never sends anything: staff send by hand.

A model turns the technician's raw note into two wording fields and nothing else; code writes every other line
and the report checklist has the last word.
"""

from __future__ import annotations

import re

from redadair_hub_agent import CrewJob, CrewResult, Decision, step

from redmen_ops.cards import draft_card, missing_card, return_visit_card, stopped_card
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
from redmen_ops.deps import Deps, get_deps
from redmen_ops.domain.job_ref import BadJobRef, DraftKind, EventKind, JobRef
from redmen_ops.domain.visit import Visit
from redmen_ops.domain.visit_check import check_completed_visit
from redmen_ops.drafting.notice_templates import format_day
from redmen_ops.drafting.report_builder import NOTHING_FURTHER, ReportWording, build_report
from redmen_ops.drafting.report_checklist import check_report
from redmen_ops.drafting.review_loop import ModelUnavailable, review, write_report_wording
from redmen_ops.logging_config import get_logger
from redmen_ops.watch.assemble import assemble_visit
from redmen_ops.watch.events import find_for

log = get_logger(__name__)

KIND = DraftKind.SERVICE_REPORT.value
_WHAT = frozenset({"completed", "service_report"})
_CARD = re.compile(r"(check|service_report)-(\d{1,10})")
_FAILED = "Something went wrong drafting this report. Nothing was changed."
_MODEL_DOWN = "The report could not be written just now. Nothing was drafted."
_NOT_CUSTOMER = "The technician marked the work note as not for the customer"
_REFUSED = "That card is not one of this crew's cards."

_runner = RunnerHolder()
set_runner = _runner.set  # replace the model runner (tests); None puts the real one back


async def find() -> list[dict[str, str]]:
    return await find_for({EventKind.COMPLETED}, lambda e: f"{e.schedule_id}:completed")


def _missing_on_the_day(deps: Deps, visit: Visit) -> list[str]:
    """What staff accepted as missing when they said the visit is finished; empty if they said nothing."""
    if deps.ledger.get_visit_decision(visit.schedule.id) != "finished":
        return []
    return check_completed_visit(visit, deps.rules)


def _with_missing(wording: ReportWording, missing: list[str]) -> ReportWording:
    prefix = f"Not recorded on the day: {' '.join(missing)}"
    still = wording.still_to_do.strip()
    combined = prefix if still in ("", NOTHING_FURTHER) else f"{prefix} {still}"
    return ReportWording(work_completed=wording.work_completed, still_to_do=combined)


def _note_hidden(visit: Visit) -> bool:
    return bool(visit.work_note.strip()) and not visit.work_note_customer_visible


def _extra_facts(visit: Visit, missing: list[str]) -> list[dict[str, str]]:
    facts: list[dict[str, str]] = []
    if visit.form is not None and visit.form.items:
        failed = sum(1 for item in visit.form.items if item.result == "Fail")
        facts.append(
            {
                "label": "Tests",
                "value": f"{len(visit.form.items)} tested, {failed} failed",
                "tone": "warn" if failed else "",
            }
        )
    if _note_hidden(visit):
        facts.append({"label": "Check", "value": _NOT_CUSTOMER, "tone": "warn"})
    if not visit.has_contact_email:
        facts.append(dict(NO_EMAIL_CHECK))
    facts.extend({"label": "Missing on the day", "value": m, "tone": "warn"} for m in missing)
    return facts


def _review_facts(visit: Visit) -> dict[str, str]:
    return {
        "site": visit.site_name,
        "visit_day": format_day(visit.visit_day),
        "technician": visit.technician_name,
    }


async def _draft_report(deps: Deps, visit: Visit, missing: list[str], fingerprint: str) -> CrewResult:
    """Write, check, save and post the report draft. `missing` is only filled when staff said "finished"."""
    step("Writing the report")
    wording = await write_report_wording(visit.work_note, _runner.current)
    if missing:
        wording = _with_missing(wording, missing)
    text = build_report(visit, wording)
    problems = check_report(text, visit)
    passed = not problems
    if problems:
        outcome = await review(
            KIND,
            text,
            _review_facts(visit),
            checklist=lambda t: check_report(t, visit),
            runner=_runner.current,
        )
        text, passed, problems = outcome.text, outcome.passed, outcome.problems
    passed = passed and not _note_hidden(visit)
    draft_id = deps.ledger.save_draft(visit.schedule.id, KIND, text, passed, problems)
    draft_card(
        visit, DraftKind.SERVICE_REPORT, draft_id, text, passed, problems, _extra_facts(visit, missing)
    )
    return CrewResult("needs_a_person", "A service report is ready to check.", fingerprint=fingerprint)


async def run(job: CrewJob) -> CrewResult:
    try:
        ref = JobRef.parse(job.job)
        if ref.what not in _WHAT:
            raise BadJobRef("not a report")
    except BadJobRef:
        return CrewResult("failed", "That is not a visit this crew knows.")
    claimed: tuple[Deps, int] | None = None
    visit: Visit | None = None
    try:
        step("Reading the visit")
        deps = get_deps()
        sid = ref.schedule_id
        visit = await assemble_visit(sid, deps)
        if visit is None:
            stopped_card("This visit is no longer booked", "It may have been cancelled or moved.", job.job)
            return CrewResult("done", "The visit is no longer booked.")
        if not any(s.status_name == "Completed" for s in visit.statuses):
            return CrewResult("done", "The visit is not marked completed yet.")
        if deps.ledger.get_visit_decision(sid) == "return_visit":
            return CrewResult("done", "A return visit was recorded for this visit, so no report is drafted.")

        if deps.ledger.claim(sid, KIND):
            claimed = (deps, sid)
        else:
            latest = deps.ledger.latest_draft(sid, KIND)
            asked_again = ref.what == "service_report" and (latest is None or latest.status != "waiting")
            if not asked_again:  # a person asked again and the old draft is closed: a fresh draft is allowed
                return CrewResult("done", "The service report for this visit was already drafted.")

        missing = check_completed_visit(visit, deps.rules)
        if missing and deps.ledger.get_visit_decision(sid) != "finished":
            missing_card(visit, missing)
            claimed = None  # the card is this visit's outcome until staff decide
            return CrewResult(
                "needs_a_person",
                "The visit was marked completed but something is missing. No report was drafted.",
                fingerprint=job.job,
            )
        result = await _draft_report(deps, visit, missing, job.job)
        claimed = None
        return result
    except ModelUnavailable:
        tell_staff_it_failed(visit, job.job, log)
        return CrewResult("failed", _MODEL_DOWN)
    except Exception as error:
        log_failure(log, "service report", error)
        tell_staff_it_failed(visit, job.job, log)
        return CrewResult("failed", _FAILED)
    finally:
        if claimed is not None:  # also on cancellation: nothing was posted, so let a later look retry
            claimed[0].ledger.release(claimed[1], KIND)


def _is_waiting_missing_card(deps: Deps, visit: Visit) -> bool:
    """A "something is missing" card is only real while the visit is completed, holds the report claim that
    card keeps, and has no report draft. What was missing may have arrived since the card was posted."""
    sid = visit.schedule.id
    return (
        any(s.status_name == "Completed" for s in visit.statuses)
        and deps.ledger.is_claimed(sid, KIND)
        and deps.ledger.latest_draft(sid, KIND) is None
    )


async def _answer_check(d: Decision, sid: int) -> CrewResult:
    """Staff answer the "something is missing" card."""
    visit: Visit | None = None
    try:
        if d.decision not in ("finished", "return_visit"):
            return CrewResult("done", "Noted.")
        deps = get_deps()
        decided = deps.ledger.get_visit_decision(sid)
        visit = await assemble_visit(sid, deps)
        waiting = visit is not None and _is_waiting_missing_card(deps, visit)
        # "finished" pressed again while no report exists yet (the model was down): try the draft again
        retry = decided == "finished" and d.decision == "finished" and waiting
        if decided is not None and not retry:
            return CrewResult("done", "This visit was already decided.")
        if visit is None or not waiting:
            return CrewResult("failed", _REFUSED)  # a forged or old card: change nothing
        who = who_name(d)
        if d.decision == "return_visit":
            deps.ledger.set_visit_decision(sid, "return_visit", who)
            return_visit_card(visit, cleaned_note(d) or "No reason given")
            return CrewResult("done", "Recorded: a return visit is needed. No report was drafted.")
        deps.ledger.set_visit_decision(sid, "finished", who)  # the staff note is stored nowhere
        missing = check_completed_visit(visit, deps.rules)
        return await _draft_report(deps, visit, missing, f"{sid}:completed")
    except ModelUnavailable:
        tell_staff_it_failed(visit, f"{sid}:completed", log)
        return CrewResult("failed", _MODEL_DOWN)
    except Exception as error:
        log_failure(log, "service report decision", error)
        tell_staff_it_failed(visit, f"{sid}:completed", log)
        return CrewResult("failed", ANSWER_FAILED)


def _plan(deps: Deps, visit: Visit) -> Revision:
    return Revision(
        _review_facts(visit),
        lambda t: check_report(t, visit),
        _extra_facts(visit, _missing_on_the_day(deps, visit)),
        hold=_note_hidden(visit),
    )


async def on_decision(d: Decision) -> CrewResult:
    match = match_card(_CARD, d.card)
    if match is None:
        return CrewResult("failed", _REFUSED)
    family, sid = match.group(1), int(match.group(2))
    if family == "check":
        return await _answer_check(d, sid)
    return await answer_draft(
        d,
        DraftKind.SERVICE_REPORT,
        sid,
        load_visit=lambda deps, sid: assemble_visit(sid, deps),
        next_text="Staff send this report by hand. Nothing was sent by Redmen Ops.",
        plan=_plan,
        runner=_runner,
        log=log,
        label="service report decision",
    )
