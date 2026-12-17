"""Service report crew: when a visit is marked Completed and somebody asks for a report there, it first checks
the visit was really finished, then drafts. It never sends anything: staff send by hand.

Two kinds of draft, as the list of who asks for reports says:
- the test sheet: a short fixed email with the photo of the sheet the technician signed, passed on as it is;
- the written service report: a model turns the technician's raw note into two wording fields, nothing else;
  code writes every other line and the report checklist has the last word.

It also shows the list for one visit, and changes it when staff press a button on that card.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from redadair_hub_agent import CrewJob, CrewResult, Decision, step

from redmen_ops.cards import (
    LIST_DOCUMENTS,
    LIST_LEVELS,
    LIST_OFTEN,
    MISSING_NOTE,
    NO_EMAIL_DRAFTED_NOTE,
    NO_SHEET_NOTE,
    draft_card,
    missing_card,
    report_list_card,
    request_words,
    return_visit_card,
    stopped_card,
)
from redmen_ops.clock import SYDNEY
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
from redmen_ops.domain.job_ref import REPORT_LIST, BadJobRef, DraftKind, EventKind, JobRef
from redmen_ops.domain.report_request_models import ReportRequest
from redmen_ops.domain.visit import Visit
from redmen_ops.domain.visit_check import check_completed_visit
from redmen_ops.drafting.notice_templates import format_day
from redmen_ops.drafting.report_builder import NOTHING_FURTHER, ReportWording, build_report
from redmen_ops.drafting.report_checklist import check_report
from redmen_ops.drafting.review_loop import ModelUnavailable, review, write_report_wording
from redmen_ops.drafting.test_sheet_email import (
    build_test_sheet_email,
    check_test_sheet_email,
    test_sheet_facts,
)
from redmen_ops.logging_config import get_logger
from redmen_ops.watch.assemble import assemble_visit
from redmen_ops.watch.events import find_for
from redmen_ops.watch.report_list import Wanted, covers, frequencies_of, report_list, wanted
from redmen_ops.watch.test_sheet import TestSheet, find_test_sheet

log = get_logger(__name__)

REPORT = DraftKind.SERVICE_REPORT
SHEET = DraftKind.TEST_SHEET
_WHAT = frozenset({"completed", REPORT.value, SHEET.value})
_CARD = re.compile(r"(check|service_report|test_sheet|list)-(\d{1,10})")
_REMOVE = re.compile(r"remove_(\d{1,10})", re.ASCII)
_FAILED = "Something went wrong drafting this report. Nothing was changed."
_MODEL_DOWN = "The report could not be written just now. Nothing was drafted."
_NOT_CUSTOMER = "The technician marked the work note as not for the customer"
_NOBODY_ASKS = "Nobody asks for a test sheet or a service report for this visit."
_READY = {
    (SHEET,): "A test sheet email is ready to check.",
    (REPORT,): "A service report is ready to check.",
    (SHEET, REPORT): "A test sheet email and a service report are ready to check.",
}
_ALREADY = {
    SHEET: "The test sheet email for this visit was already drafted.",
    REPORT: "The service report for this visit was already drafted.",
}
SEND_WITH_SHEET = (
    "Staff send this email by hand, with the test sheet attached. Nothing was sent by Redmen Ops."
)
CHECK_SIGNED = "Check that the technician signed the test sheet"
HOW_OFTEN_UNCLEAR = "The job name does not say how often this test is done: check the client wants this one"
_REFUSED = "That card is not one of this crew's cards."

_runner = RunnerHolder()
set_runner = _runner.set  # replace the model runner (tests); None puts the real one back


async def find() -> list[dict[str, str]]:
    """The completed visits somebody asks for a report on. The others are not offered at all: a run that
    drafts nothing would leave a needless card in the Hub."""
    deps = get_deps()
    items = await find_for({EventKind.COMPLETED}, lambda e: f"{e.schedule_id}:completed")
    return [i for i in items if (await _wanted_for(deps, JobRef.parse(i["job"]).schedule_id)).any]


async def _wanted_for(deps: Deps, sid: int) -> Wanted:
    schedule = await deps.simpro.get_schedule(sid)
    job = await deps.simpro.get_job(schedule.job_id) if schedule is not None else None
    if job is None:
        return Wanted()
    return wanted(sid, job, await report_list(deps), deps.rules)


def _kinds_of(asked: Wanted) -> list[DraftKind]:
    return [k for k, on in ((SHEET, asked.test_sheet), (REPORT, asked.service_report)) if on]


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


def _test_facts(visit: Visit) -> list[dict[str, str]]:
    if visit.form is None or not visit.form.items:
        return []
    failed = sum(1 for item in visit.form.items if item.result == "Fail")
    value = f"{len(visit.form.items)} tested, {failed} failed"
    return [{"label": "Tests", "value": value, "tone": "warn" if failed else ""}]


def _missing_facts(missing: list[str]) -> list[dict[str, str]]:
    return [{"label": "Missing on the day", "value": m, "tone": "warn"} for m in missing]


def _extra_facts(visit: Visit, missing: list[str]) -> list[dict[str, str]]:
    facts = _test_facts(visit)
    if _note_hidden(visit):
        facts.append({"label": "Check", "value": _NOT_CUSTOMER, "tone": "warn"})
    if not visit.has_contact_email:
        facts.append(dict(NO_EMAIL_CHECK))
    return [*facts, *_missing_facts(missing)]


def _sheet_facts_on_card(
    visit: Visit, sheet: TestSheet, missing: list[str], unclear: bool
) -> list[dict[str, str]]:
    n = len(sheet.pictures)
    facts = []
    if n:
        value = "The test sheet" if n == 1 else f"{n} photos of the test sheet"
        facts.append({"label": "Attached", "value": value, "tone": ""})
    facts.append({"label": "Check", "value": CHECK_SIGNED, "tone": ""})
    facts.extend({"label": "Check", "value": p, "tone": "warn"} for p in sheet.problems)
    if unclear:
        facts.append({"label": "Check", "value": HOW_OFTEN_UNCLEAR, "tone": "warn"})
    facts.extend(_test_facts(visit))
    if not visit.has_contact_email:
        facts.append(dict(NO_EMAIL_CHECK))
    return [*facts, *_missing_facts(missing)]


def _review_facts(visit: Visit) -> dict[str, str]:
    return {
        "site": visit.site_name,
        "visit_day": format_day(visit.visit_day),
        "technician": visit.technician_name,
    }


async def _draft_report(deps: Deps, visit: Visit, missing: list[str]) -> None:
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
            REPORT.value,
            text,
            _review_facts(visit),
            checklist=lambda t: check_report(t, visit),
            runner=_runner.current,
        )
        text, passed, problems = outcome.text, outcome.passed, outcome.problems
    passed = passed and not _note_hidden(visit)
    deps.ledger.save_draft(visit.schedule.id, REPORT.value, text, passed, problems)
    draft_card(visit, REPORT, text, passed, problems, _extra_facts(visit, missing))


def _draft_sheet_email(deps: Deps, visit: Visit, sheet: TestSheet, missing: list[str], unclear: bool) -> None:
    """The fixed email with the photo of the sheet beside it. No model."""
    step("Preparing the test sheet email")
    text = build_test_sheet_email(visit, frequencies_of(visit.job))
    problems = check_test_sheet_email(text, visit)
    passed = not (problems or sheet.problems or unclear)
    deps.ledger.save_draft(visit.schedule.id, SHEET.value, text, passed, problems)
    facts = _sheet_facts_on_card(visit, sheet, missing, unclear)
    draft_card(visit, SHEET, text, passed, problems, facts, sheet.pictures)


async def _draft_all(
    deps: Deps, visit: Visit, kinds: Sequence[DraftKind], sheet: TestSheet | None, held: set[str], job: str
) -> CrewResult:
    """Draft each kind. A kind leaves `held` once its card is up, so its claim is then kept."""
    sid = visit.schedule.id
    for kind in kinds:
        if kind is SHEET and sheet is not None:
            missing = check_completed_visit(visit, deps.rules, sheet_found=True)
            unclear = (await _wanted_for(deps, sid)).how_often_unclear
            _draft_sheet_email(deps, visit, sheet, missing, unclear)
        else:
            await _draft_report(deps, visit, _missing_on_the_day(deps, visit))
        held.discard(kind.value)
    return CrewResult("needs_a_person", _READY[tuple(kinds)], fingerprint=job)


def _missing_now(deps: Deps, visit: Visit, sheet: TestSheet | None) -> list[str]:
    return check_completed_visit(visit, deps.rules, sheet_found=None if sheet is None else sheet.found)


def _post_missing(visit: Visit, missing: list[str], sheet: TestSheet | None, again: bool = False) -> None:
    if sheet is None:
        missing_card(visit, missing, MISSING_NOTE)
    elif sheet.found:
        missing_card(visit, missing, NO_EMAIL_DRAFTED_NOTE)
    else:
        missing_card(visit, missing, NO_SHEET_NOTE, ", ".join(visit.photo_names) or "None", again)


def _to_draft(
    deps: Deps, sid: int, kinds: list[DraftKind], by_staff: bool, held: set[str]
) -> list[DraftKind]:
    """The kinds not drafted yet, each claimed. When staff asked again and the old draft is closed, a fresh
    draft is allowed."""
    todo = []
    for kind in kinds:
        if deps.ledger.claim(sid, kind.value):
            held.add(kind.value)
            todo.append(kind)
        elif by_staff:
            latest = deps.ledger.latest_draft(sid, kind.value)
            if latest is None or latest.status != "waiting":
                todo.append(kind)
    return todo


async def run(job: CrewJob) -> CrewResult:
    try:
        ref = JobRef.parse(job.job)
        if ref.what not in _WHAT and ref.what != REPORT_LIST:
            raise BadJobRef("not a report")
    except BadJobRef:
        return CrewResult("failed", "That is not a visit this crew knows.")
    sid = ref.schedule_id
    visit: Visit | None = None
    held: set[str] = set()  # claims taken by this run with nothing posted for them yet
    deps: Deps | None = None
    try:
        step("Reading the visit")
        deps = get_deps()
        visit = await assemble_visit(sid, deps)
        if visit is None:
            stopped_card("This visit is no longer booked", "It may have been cancelled or moved.", job.job)
            return CrewResult("done", "The visit is no longer booked.")
        if ref.what == REPORT_LIST:
            report_list_card(visit, await _entries_for(deps, visit))
            return CrewResult("done", "The list for this visit is shown.", fingerprint=job.job)
        if not any(s.status_name == "Completed" for s in visit.statuses):
            return CrewResult("done", "The visit is not marked completed yet.")
        if deps.ledger.get_visit_decision(sid) == "return_visit":
            return CrewResult("done", "A return visit was recorded for this visit, so no report is drafted.")

        by_staff = ref.what != "completed"
        kinds = [DraftKind(ref.what)] if by_staff else _kinds_of(await _wanted_for(deps, sid))
        if not kinds:
            return CrewResult("done", _NOBODY_ASKS)
        todo = _to_draft(deps, sid, kinds, by_staff, held)
        if not todo:
            return CrewResult("done", _ALREADY[kinds[0]])

        sheet = await find_test_sheet(visit, deps) if SHEET in todo else None
        missing = _missing_now(deps, visit, sheet)
        finished = deps.ledger.get_visit_decision(sid) == "finished"
        if missing and (not finished or (sheet is not None and not sheet.found)):
            _post_missing(visit, missing, sheet)
            held.clear()  # the card is this visit's outcome until staff decide
            return CrewResult(
                "needs_a_person",
                "The visit was marked completed but something is missing. "
                + ("No report was drafted." if sheet is None else "No email was drafted."),
                fingerprint=job.job,
            )
        return await _draft_all(deps, visit, todo, sheet, held, job.job)
    except ModelUnavailable:
        tell_staff_it_failed(visit, job.job, log)
        return CrewResult("failed", _MODEL_DOWN)
    except Exception as error:
        log_failure(log, "service report", error)
        tell_staff_it_failed(visit, job.job, log)
        return CrewResult("failed", _FAILED)
    finally:
        for kind in (
            held if deps is not None else ()
        ):  # also on cancellation: nothing was posted, so let a later look retry
            deps.ledger.release(sid, kind)  # type: ignore[union-attr]


def _kinds_waiting(deps: Deps, visit: Visit) -> list[DraftKind]:
    """What a "something is missing" card holds back. The card is only real while the visit is completed and a
    claim is held with no draft for it. What was missing may have arrived since the card was posted."""
    sid = visit.schedule.id
    if not any(s.status_name == "Completed" for s in visit.statuses):
        return []
    return [
        kind
        for kind in (SHEET, REPORT)
        if deps.ledger.is_claimed(sid, kind.value) and deps.ledger.latest_draft(sid, kind.value) is None
    ]


async def _answer_check(d: Decision, sid: int) -> CrewResult:
    """Staff answer the "something is missing" card."""
    visit: Visit | None = None
    try:
        if d.decision not in ("finished", "return_visit"):
            return CrewResult("done", "Noted.")
        deps = get_deps()
        decided = deps.ledger.get_visit_decision(sid)
        visit = await assemble_visit(sid, deps)
        waiting = _kinds_waiting(deps, visit) if visit is not None else []
        # "finished" pressed again while a draft does not exist yet (the model was down): try it again
        retry = decided == "finished" and d.decision == "finished" and bool(waiting)
        if decided is not None and not retry:
            return CrewResult("done", "This visit was already decided.")
        if visit is None or not waiting:
            return CrewResult("failed", _REFUSED)  # a forged or old card: change nothing
        who = who_name(d)
        if d.decision == "return_visit":
            deps.ledger.set_visit_decision(sid, "return_visit", who)
            return_visit_card(visit, cleaned_note(d) or "No reason given")
            return CrewResult("done", "Recorded: a return visit is needed. No report was drafted.")
        sheet = await find_test_sheet(visit, deps) if SHEET in waiting else None
        if sheet is not None and not sheet.found:
            # with no test sheet there is nothing to send, so the visit stays undecided and the card returns
            _post_missing(visit, _missing_now(deps, visit, sheet), sheet, again=True)
            return CrewResult(
                "needs_a_person", "The test sheet is still not on the job. No email was drafted."
            )
        deps.ledger.set_visit_decision(sid, "finished", who)  # the staff note is stored nowhere
        return await _draft_all(deps, visit, waiting, sheet, set(), f"{sid}:completed")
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


# ---- the test sheet draft ----


async def _answer_sheet(d: Decision, sid: int) -> CrewResult:
    """Staff answer the test sheet email: the photo is read again, so it stays on the card."""
    sheet = TestSheet()
    unclear = False

    async def load(deps: Deps, sid: int) -> Visit | None:
        nonlocal sheet, unclear
        visit = await assemble_visit(sid, deps)
        if visit is not None:
            sheet = await find_test_sheet(visit, deps)
            unclear = (await _wanted_for(deps, sid)).how_often_unclear
        return visit

    def plan(deps: Deps, visit: Visit) -> Revision:
        missing = check_completed_visit(visit, deps.rules, sheet_found=sheet.found)
        return Revision(
            test_sheet_facts(visit),
            lambda t: check_test_sheet_email(t, visit),
            _sheet_facts_on_card(visit, sheet, missing, unclear),
            hold=bool(sheet.problems) or unclear or not sheet.found,
        )

    return await answer_draft(
        d,
        SHEET,
        sid,
        load_visit=load,
        next_text=SEND_WITH_SHEET,
        plan=plan,
        runner=_runner,
        log=log,
        label="test sheet decision",
        pictures=lambda: sheet.pictures,
    )


# ---- who asks for a report ----


async def _entries_for(deps: Deps, visit: Visit) -> list[ReportRequest]:
    return [e for e in await report_list(deps) if covers(e, visit.schedule.id, visit.job)]


def _new_entry(d: Decision, deps: Deps, visit: Visit) -> ReportRequest | None:
    """The entry staff chose on the card, or None when a choice is not one the card offers."""
    chosen = (d.value or {}).get("fields")
    if not isinstance(chosen, dict):
        return None
    level = LIST_LEVELS.get(str(chosen.get("who")))
    document, often = str(chosen.get("document")), str(chosen.get("often"))
    if level == "visit":
        often = "This visit only"
    elif often not in LIST_OFTEN:
        return None
    customer = visit.job.customer
    if level is None or document not in LIST_DOCUMENTS or (level == "client" and customer is None):
        return None
    return ReportRequest.model_validate(
        {
            "ID": 0,  # the list gives it its number
            "Level": level,
            "CustomerID": customer.id if customer is not None else 0,
            "SiteID": None if level == "client" else visit.job.site.id,
            "VisitID": visit.schedule.id if level == "visit" else None,
            "Document": document,
            "When": often,
            "AddedOn": deps.clock.now().astimezone(SYDNEY).date(),
        }
    )


async def _answer_list(d: Decision, sid: int) -> CrewResult:
    """Staff add to or remove from the list. It is our own record: nothing is written to Simpro."""
    try:
        deps = get_deps()
        visit = await assemble_visit(sid, deps)
        if visit is None:
            return CrewResult("failed", _REFUSED)
        remove = _REMOVE.fullmatch(d.decision)
        if d.decision == "add":
            entry = _new_entry(d, deps, visit)
            if entry is None:
                return CrewResult("failed", "Please choose one answer for each question.")
            await report_list(deps)  # the starting list goes in before the first change
            added = deps.ledger.add_report_request(entry, who_name(d))
            changed = f"{'Added' if added is not None else 'Already on the list'}: {request_words(entry)}"
        elif remove is not None:
            number = int(remove.group(1))
            old = next((e for e in await _entries_for(deps, visit) if e.id == number), None)
            if old is None:
                return CrewResult("failed", "That is no longer on the list for this visit.")
            deps.ledger.remove_report_request(number, who_name(d))
            changed = f"Removed: {request_words(old)}"
        else:
            return CrewResult("done", "Noted.")
        report_list_card(visit, await _entries_for(deps, visit), changed)
        return CrewResult("done", changed)
    except Exception as error:
        log_failure(log, "report list decision", error)
        return CrewResult("failed", ANSWER_FAILED)


async def on_decision(d: Decision) -> CrewResult:
    match = match_card(_CARD, d.card)
    if match is None:
        return CrewResult("failed", _REFUSED)
    family, sid = match.group(1), int(match.group(2))
    if family == "check":
        return await _answer_check(d, sid)
    if family == "list":
        return await _answer_list(d, sid)
    if family == SHEET.value:
        return await _answer_sheet(d, sid)
    return await answer_draft(
        d,
        REPORT,
        sid,
        load_visit=lambda deps, sid: assemble_visit(sid, deps),
        next_text="Staff send this report by hand. Nothing was sent by Redmen Ops.",
        plan=_plan,
        runner=_runner,
        log=log,
        label="service report decision",
    )
