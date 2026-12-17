"""The cards staff see in the Hub. Every word that reaches the Hub's `card` passes through `redact` here.

Cards hold words, facts, buttons, one text file and, for a test sheet, the technician's own photo of it. What
we write never holds a contact detail, and no button writes to another system. The photo is passed on as is.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from datetime import date
from functools import lru_cache
from typing import TYPE_CHECKING, Any

from redadair_hub_agent import card

from redmen_ops.clock import hhmm
from redmen_ops.domain.job_ref import DraftKind
from redmen_ops.domain.report_request_models import ReportRequest
from redmen_ops.domain.simpro_models import Job
from redmen_ops.domain.visit import Visit
from redmen_ops.drafting.notice_templates import format_day
from redmen_ops.drafting.reply_reader import Outcome, ReplyReading
from redmen_ops.guardrails.redact import redact
from redmen_ops.rules import Rules, load_rules
from redmen_ops.store.ledger import FieldNotes
from redmen_ops.watch.events import NOT_STEPS, STEP_NAMES, VisitEvent
from redmen_ops.watch.jobs import BOARD_ORDER, STATE_WORDS, JobLine, JobState, in_board_order

if TYPE_CHECKING:
    from redmen_ops.watch.availability import Proposal

REVIEW_ACTIONS: list[dict[str, str]] = [
    {"decision": "good", "label": "Draft is good"},
    {"decision": "changes", "label": "Needs changes", "input": "note"},
    {"decision": "not_needed", "label": "Not needed", "input": "note"},
]
MISSING_ACTIONS: list[dict[str, str]] = [
    {"decision": "finished", "label": "The visit is finished"},  # no note: the Hub would insist on one
    {"decision": "return_visit", "label": "Needs a return visit", "input": "note"},
]

DRAFT_NOTE = "A draft only. Nothing is sent: staff send the email by hand."
# The Hub keeps every card open until someone presses its own "Seen" button: say what is left to do.
SENT_NOTE = "Press Seen once you have sent it."
NO_SHEET_NOTE = (
    "No email was drafted, because the test sheet is not on the job. Ask the technician to add the photo in "
    'Simpro, then press "The visit is finished" and the job is checked again.'
)
NO_EMAIL_DRAFTED_NOTE = "No email was drafted. Decide whether the visit is finished or needs a return visit."
MISSING_NOTE = "No report was drafted. Decide whether the visit is finished or needs a return visit."
NOTE_CHARS = 600

_TITLES = {
    DraftKind.VISIT_NOTICE: "Visit notice to approve",
    DraftKind.ON_THE_WAY: '"On the way" email to approve',
    DraftKind.NO_LONGER_ON_THE_WAY: '"No longer on the way" email to approve',
    DraftKind.VISIT_MOVED: '"Visit moved" email to approve',
    DraftKind.SERVICE_REPORT: "Service report to approve",
    DraftKind.ASK_WHY: '"Why was the visit not approved" email to approve',
    DraftKind.DECLINED: "Email to the KAM and the CEA to approve",
    DraftKind.TEST_SHEET: "Test sheet email to approve",
}
_FILE_STEMS = {
    DraftKind.VISIT_NOTICE: "visit-notice",
    DraftKind.ON_THE_WAY: "on-the-way",
    DraftKind.NO_LONGER_ON_THE_WAY: "no-longer-on-the-way",
    DraftKind.VISIT_MOVED: "visit-moved",
    DraftKind.SERVICE_REPORT: "service-report",
    DraftKind.ASK_WHY: "ask-why",
    DraftKind.DECLINED: "declined",
    DraftKind.TEST_SHEET: "test-sheet-email",
}


@lru_cache(maxsize=1)
def _rules() -> Rules:
    return load_rules()


def _fact(label: str, value: str, tone: str = "") -> dict[str, str]:
    return {"label": label, "value": value, "tone": tone}


def short_day(d: date) -> str:
    """For a card title, for example `Wed 20 Nov`: it tells apart the visits of one job."""
    weekday, day, month, _year = format_day(d).split()
    return f"{weekday[:3]} {day} {month[:3]}"


def site_and_name(site_name: str, job_name: str) -> str:
    """`site: job name`, or only the site when the job has no name (some Simpro jobs have none)."""
    return f"{site_name}: {job_name}" if job_name.strip() else site_name


def _rules_fact() -> dict[str, str]:
    return _fact("Rules", _rules().version, "muted")


def _clean_fact(fact: dict[str, Any]) -> dict[str, str]:
    return {
        "label": redact(str(fact["label"])),
        "value": redact(str(fact["value"])),
        "tone": str(fact.get("tone", "")),
    }


def _post(
    *,
    title: str,
    card_id: str = "",
    job: str = "",
    facts: Sequence[dict[str, Any]] = (),
    actions: Sequence[dict[str, Any]] = (),
    note: str = "",
    files: Iterable[tuple[str, bytes]] = (),
    pictures: Iterable[tuple[str, bytes]] = (),
    icon: str = "",
) -> None:
    """The one place a card is handed to the kit. Titles, notes, facts, button labels, file names and the text
    of the files lose any email address or phone number first. Pictures keep their content as it is."""
    clean_actions = [{**a, "label": redact(str(a["label"]))} for a in actions]
    clean_files = [
        (redact(name), redact(data.decode("utf-8", errors="replace")).encode("utf-8")) for name, data in files
    ]
    card(
        title=redact(title),
        card_id=card_id,
        job=job,
        facts=[_clean_fact(f) for f in facts if str(f["value"]).strip()],  # an empty row says nothing
        actions=clean_actions,
        note=redact(note),
        files=[*clean_files, *((redact(name), data) for name, data in pictures)],
        icon=icon,
    )


def visit_facts(visit: Visit, rules: Rules) -> list[dict[str, str]]:
    technician = visit.technician_name + (" (contractor)" if visit.is_contractor else "")
    return [
        _fact("Site", visit.site_name),
        _fact("Visit", str(visit.schedule.id)),
        _fact("Day", format_day(visit.visit_day)),
        _fact("Technician", technician),
        _fact("Job", visit.job.name),
        _fact("Rules", rules.version, "muted"),
    ]


def progress_card(visit: Visit, events: list[VisitEvent], flags: list[str]) -> None:
    facts = visit_facts(visit, _rules())
    for event in sorted((e for e in events if e.kind not in NOT_STEPS), key=lambda e: e.occurred_at):
        value = format_day(event.day) if event.day is not None else hhmm(event.occurred_at)
        facts.append(_fact(STEP_NAMES[event.kind], value))
    facts.extend(_fact("Check", flag, "warn") for flag in flags)
    sid = visit.schedule.id
    _post(
        title=f"{visit.technician_name}: {visit.site_name}, {short_day(visit.visit_day)}",
        card_id=f"visit-{sid}",
        job=str(visit.job.id),  # the Hub shows this as "Job ...": the Simpro job, not the visit
        facts=facts,
        icon="info",
    )


def draft_card(
    visit: Visit,
    kind: DraftKind,
    text: str,
    passed: bool,
    problems: list[str],
    extra_facts: Sequence[dict[str, Any]] = (),
    pictures: Iterable[tuple[str, bytes]] = (),
) -> None:
    sid = visit.schedule.id
    facts = [*visit_facts(visit, _rules()), *extra_facts, *(_fact("To check", p, "warn") for p in problems)]
    _post(
        title=f"{_TITLES[kind]}: {visit.site_name}, {short_day(visit.visit_day)}",
        card_id=f"{kind.value}-{sid}",
        job=str(visit.job.id),  # the Hub shows this as "Job ...": the Simpro job, not the visit
        facts=facts,
        actions=REVIEW_ACTIONS,
        note=DRAFT_NOTE,
        files=[(f"{_FILE_STEMS[kind]}-{sid}.txt", text.encode("utf-8"))],
        pictures=pictures,
        icon="approve" if passed else "decide",
    )


def missing_card(
    visit: Visit, missing: list[str], note: str = MISSING_NOTE, photos: str = "", again: bool = False
) -> None:
    """`photos` names the photos that are on the job, shown when the test sheet is not one of them. `again`:
    staff said the visit is finished and the job was looked at once more."""
    heading = "Checked again, still no test sheet" if again else "Completed, but something is missing"
    sid = visit.schedule.id
    facts = [*visit_facts(visit, _rules()), *(_fact("Missing", m, "warn") for m in missing)]
    facts.append(_fact("Photos on the job", photos))
    _post(
        title=f"{heading}: {visit.site_name}, {short_day(visit.visit_day)}",
        card_id=f"check-{sid}",
        job=str(visit.job.id),  # the Hub shows this as "Job ...": the Simpro job, not the visit
        facts=facts,
        actions=MISSING_ACTIONS,
        note=note,
        icon="decide",
    )


def return_visit_card(visit: Visit, reason: str) -> None:
    """Replaces the "something is missing" card (same id) once staff say a return visit is needed."""
    sid = visit.schedule.id
    _post(
        title=f"Return visit needed: {visit.site_name}, {short_day(visit.visit_day)}",
        card_id=f"check-{sid}",
        job=str(visit.job.id),  # the Hub shows this as "Job ...": the Simpro job, not the visit
        facts=[
            *visit_facts(visit, _rules()),
            _fact("Why", reason),
            _fact("Next", "No report was drafted. Book the return visit in Simpro as usual."),
        ],
        icon="done",
    )


def stopped_card(title: str, why: str, job: str, job_number: int | None = None) -> None:
    """`job` is the crew's reference (it gives the card its id); `job_number` is the Simpro job the Hub shows
    as "Job ...". Without one the Hub shows no job number, never the visit's number."""
    schedule = job.split(":")[0]
    card_id = f"stopped-{schedule}" if schedule.isdigit() else ""
    label = str(job_number) if job_number is not None else ""
    _post(title=title, card_id=card_id, job=label, facts=[_fact("Why", why)], icon="stopped")


def info_card(visit: Visit, title: str, why: str) -> None:
    """A card that only tells staff something: no buttons, no file."""
    sid = visit.schedule.id
    _post(
        title=title,
        card_id=f"info-{sid}",
        job=str(visit.job.id),  # the Hub shows this as "Job ...": the Simpro job, not the visit
        facts=[*visit_facts(visit, _rules()), _fact("Why", why)],
        icon="info",
    )


def no_email_card(visit: Visit, kind: DraftKind) -> None:
    """Edge case 7: no email address on file for the client, so no email was drafted. Staff are told at once.

    Phase 1 sends nothing, so an email that bounces cannot happen yet: that is Phase 2."""
    sid = visit.schedule.id
    _post(
        title=f"No email on file: {visit.site_name}, {short_day(visit.visit_day)}",
        card_id=f"no-email-{sid}",
        job=str(visit.job.id),  # the Hub shows this as "Job ...": the Simpro job, not the visit
        facts=[
            *visit_facts(visit, _rules()),
            _fact("Email", _TITLES[kind].removesuffix(" to approve")),
            _fact("Why", "There is no email address on file for the client, so no email was drafted."),
            _fact("Next", "Phone the client, or add their email address in Simpro and ask Redmen Ops again."),
        ],
        icon="decide",
    )


def call_ahead_card(visit: Visit, line: str) -> None:
    """The job notes carry a call request: the technician calls the client before going."""
    sid = visit.schedule.id
    _post(
        title=f"Call before going: {visit.site_name}, {short_day(visit.visit_day)}",
        card_id=f"call-{sid}",
        job=str(visit.job.id),  # the Hub shows this as "Job ...": the Simpro job, not the visit
        facts=[
            *visit_facts(visit, _rules()),
            _fact("Why", "The client asked for a call before the visit."),
            _fact("Call request in the notes", line),
            _fact("Next", "The technician should call the client before going."),
        ],
        icon="info",
    )


WAITING_NEXT = "Paste the client's reply when it arrives, or record an answer given by phone."
WAITING_PHONE_NEXT = "No notice was sent by email. Record the client's answer given by phone."
# The Hub shows its own note box, with these words in it, above the reply box; a decline needs it filled.
PHONE_BOX_NOTE = (
    'By phone: type the reason in the box "What, word for word" before you press Declined by phone.'
)
REPLY_BOX_NOTE = 'By email: paste it in the box "The client\'s reply", then press Client replied.'


def waiting_card(
    visit: Visit, round_: int, *, phone_only: bool = False, asked_for: date | None = None
) -> None:
    """Staff paste the client's reply here, or record an answer given by phone.

    `phone_only`: no notice went out by email (no email on file, or staff marked it not needed), so there
    is no reply to paste: only the two phone answers. `asked_for`: the round is for a date the client asked
    for, not booked yet."""
    sid = visit.schedule.id
    reply_field = {
        "key": "reply",
        "label": "The client's reply",
        "kind": "long",
        "required": True,
        "hint": "Paste the reply. Remove email addresses and phone numbers first.",
    }
    replied = {"decision": "replied", "label": "Client replied", "input": "fields", "fields": [reply_field]}
    asked = [_fact("Date the client asked for", format_day(asked_for))] if asked_for is not None else []
    _post(
        title=f"Waiting for the client: {visit.site_name}, {short_day(visit.visit_day)}",
        card_id=f"waiting-{sid}-{round_}",
        job=str(visit.job.id),  # the Hub shows this as "Job ...": the Simpro job, not the visit
        facts=[
            *visit_facts(visit, _rules()),
            _fact("Notice", f"Notice {round_}"),
            *asked,
            _fact("Next", WAITING_PHONE_NEXT if phone_only else WAITING_NEXT),
        ],
        actions=[
            *([] if phone_only else [replied]),
            {"decision": "approved_by_phone", "label": "Approved by phone"},
            {"decision": "declined_by_phone", "label": "Declined by phone", "input": "note"},
        ],
        note=PHONE_BOX_NOTE if phone_only else f"{REPLY_BOX_NOTE} {PHONE_BOX_NOTE}",
        icon="decide",
    )


_OUTCOME_WORDS = {
    Outcome.APPROVED: "Approved",
    Outcome.NOT_APPROVED: "Not approved",
    Outcome.DECLINED: "Declined",
    Outcome.NEW_DATE: "Asked for a different date",
    Outcome.MORE_NOTICE: "Asked for more notice",
    Outcome.NOT_CLEAR: "Not clear",
}


def reading_card(visit: Visit, round_: int, reading: ReplyReading, reply_text: str) -> None:
    """The crew's reading of the pasted reply, beside the reply. Staff press the outcome."""
    sid = visit.schedule.id
    words = _OUTCOME_WORDS[reading.outcome]
    if reading.outcome is Outcome.NOT_APPROVED and not reading.reason:
        words += " (no reason given)"
    hint = (
        f"The crew found {format_day(reading.asked_for)}"
        if reading.asked_for is not None
        else "Pick the date the client asked for"
    )
    date_field = {
        "key": "new_date",
        "label": "The date the client asked for",
        "kind": "date",
        "required": True,
        "hint": hint,
    }
    _post(
        title=f"The client replied: {visit.site_name}, {short_day(visit.visit_day)}",
        card_id=f"reply-{sid}-{round_}",
        job=str(visit.job.id),  # the Hub shows this as "Job ...": the Simpro job, not the visit
        facts=[
            *visit_facts(visit, _rules()),
            _fact("Crew's reading", words),
            _fact("Reason given", reading.reason or ""),
            _fact("Date asked for", format_day(reading.asked_for) if reading.asked_for is not None else ""),
        ],
        actions=[
            {"decision": "approved", "label": "Approved"},
            {"decision": "ask_why", "label": "Not approved, ask why"},
            {"decision": "declined", "label": "Declined"},
            {"decision": "new_date", "label": "Different date", "input": "fields", "fields": [date_field]},
            {"decision": "more_notice", "label": "More notice"},
            {"decision": "not_clear", "label": "Not clear"},
        ],
        note="The crew only reads the reply. Nothing changes until staff press an outcome.",
        files=[("client-reply.txt", reply_text.encode("utf-8"))],
        icon="decide",
    )


def approved_card(visit: Visit) -> None:
    sid = visit.schedule.id
    _post(
        title=f"Approved: lock the job in Simpro: {visit.site_name}, {short_day(visit.visit_day)}",
        card_id=f"approved-{sid}",
        job=str(visit.job.id),  # the Hub shows this as "Job ...": the Simpro job, not the visit
        facts=[
            *visit_facts(visit, _rules()),
            _fact("Why", "The client approved the notice."),
            _fact("Next", "Lock the job and add the parking, access instructions and material location."),
        ],
        icon="done",
    )


def no_approval_card(visit: Visit) -> None:
    sid = visit.schedule.id
    _post(
        title=f"No approval yet: {visit.site_name}, {short_day(visit.visit_day)}",
        card_id=f"no-approval-{sid}",
        job=str(visit.job.id),  # the Hub shows this as "Job ...": the Simpro job, not the visit
        facts=[
            *visit_facts(visit, _rules()),
            _fact(
                "Why",
                "No approval from the client yet. "
                "The approved process says the visit does not go ahead without it.",
            ),
        ],
        icon="stopped",
    )


def closed_card(
    visit: Visit,
    kind: DraftKind,
    verdict: str,
    label: str,
    value: str,
    text: str | None = None,
    pictures: Iterable[tuple[str, bytes]] = (),
) -> None:
    """Replaces a draft's waiting card (same id) once staff have answered: one fact, no buttons.

    `text` is given for a draft staff still have to send: it stays attached, with a note to press Seen."""
    sid = visit.schedule.id
    name = _TITLES[kind].removesuffix(" to approve")
    files = [(f"{_FILE_STEMS[kind]}-{sid}.txt", text.encode("utf-8"))] if text is not None else []
    _post(
        title=f"{verdict}: {name}: {visit.site_name}, {short_day(visit.visit_day)}",
        card_id=f"{kind.value}-{sid}",
        job=str(visit.job.id),  # the Hub shows this as "Job ...": the Simpro job, not the visit
        facts=[*visit_facts(visit, _rules()), _fact(label, value)],
        note=SENT_NOTE if text is not None else "",
        files=files,
        pictures=pictures,
        icon="done",
    )


def _signed(notes: FieldNotes) -> str:
    if notes.technician_signed and notes.customer_signed:
        return "Technician and customer"
    if notes.technician_signed:
        return "Technician only"
    if notes.customer_signed:
        return "Customer only"
    return "Not yet"


def _form(visit: Visit, notes: FieldNotes) -> str:
    if notes.form is not None:
        failed = sum(1 for item in notes.form.items if item.result == "Fail")
        return f"{len(notes.form.items)} items, {failed} failed"
    if not _rules().job_kinds[visit.job_kind].needs_test_form:
        return "Not needed for this job"
    return "Not filled in yet"


def field_notes_card(visit: Visit, notes: FieldNotes) -> None:
    sid = visit.schedule.id
    note = redact(notes.work_note).strip()[:NOTE_CHARS] or "None yet"  # redact first, then cut
    facts = [
        *visit_facts(visit, _rules()),
        _fact("Work note", note),
        _fact(
            "Photos",
            f"{len(notes.photo_names)}: {', '.join(notes.photo_names)}" if notes.photo_names else "None",
        ),
        _fact("Signed", _signed(notes)),
        _fact("Test form", _form(visit, notes)),
    ]
    if notes.work_note.strip() and not notes.customer_visible:
        facts.append(_fact("Check", "The technician marked this note as not for the customer", "warn"))
    _post(
        title=f"Notes from site: {visit.site_name}, {short_day(visit.visit_day)}",
        card_id=f"notes-{sid}",
        job=str(visit.job.id),  # the Hub shows this as "Job ...": the Simpro job, not the visit
        facts=facts,
        icon="info",
    )


# --- jobs: the board, the jobs waiting for a technician, one job ---

BOARD_ROWS = 15
BOARD_NOTE = "Read from Simpro. Ask Redmen Ops for the job board to see it again."
TO_SCHEDULE_NOTE = "Staff book the technician in Simpro. Give Redmen Ops a job number to see the job."


def _short_day(day: date | None) -> str:
    return format_day(day) if day is not None else "not recorded"


def _job_fact(line: JobLine) -> dict[str, str]:
    tone = "warn" if line.state is JobState.NOT_SCHEDULED else ""
    state = STATE_WORDS[line.state]  # first, so staff see where each job is up to at a glance
    text = f"{state}. {site_and_name(line.site_name, line.name)}. {line.where}"
    return _fact(f"Job {line.job_id}", text, tone)


def _jobs_text(heading: str, lines: Sequence[JobLine]) -> bytes:
    rows = [heading, ""]
    for line in lines:
        rows.append(f"Job {line.job_id} - {STATE_WORDS[line.state]}")
        rows.append(f"  {site_and_name(line.site_name, line.name)}")
        rows.append(f"  {line.where}")
        rows.append(f"  Issued {_short_day(line.issued)}, due {_short_day(line.due)}")
        rows.append("")
    return "\n".join(rows).encode("utf-8")


def _job_rows(lines: Sequence[JobLine]) -> list[dict[str, str]]:
    facts = [_job_fact(line) for line in lines[:BOARD_ROWS]]
    if len(lines) > BOARD_ROWS:
        facts.append(_fact("More", f"{len(lines) - BOARD_ROWS} more jobs are in the attached list", "muted"))
    return facts


def job_board_card(lines: Sequence[JobLine], day: date) -> None:
    """Every job and where it is up to, on one card that is replaced each time (same id)."""
    ordered = in_board_order(list(lines))
    counts = ", ".join(
        f"{sum(1 for line in ordered if line.state is state)} {STATE_WORDS[state].lower()}"
        for state in BOARD_ORDER
    )
    heading = f"Job board: {format_day(day)}"
    _post(
        title=heading,
        card_id="job-board",
        facts=[_fact("Jobs", f"{len(ordered)}: {counts}"), *_job_rows(ordered), _rules_fact()],
        note=BOARD_NOTE,
        files=[(f"job-board-{day.isoformat()}.txt", _jobs_text(heading, ordered))],
        icon="info",
    )


def jobs_to_schedule_card(lines: Sequence[JobLine], day: date) -> None:
    """The jobs that have no technician booked yet. `lines` holds only those jobs."""
    count = len(lines)
    if count == 0:
        title = "No jobs are waiting for a technician"
    else:
        title = f"{count} job{'s' if count != 1 else ''} waiting for a technician"
    facts = [
        _fact(
            f"Job {line.job_id}",
            f"{site_and_name(line.site_name, line.name)}. "
            f"Issued {_short_day(line.issued)}, due {_short_day(line.due)}",
        )
        for line in lines[:BOARD_ROWS]
    ]
    if count > BOARD_ROWS:
        facts.append(_fact("More", f"{count - BOARD_ROWS} more jobs are in the attached list", "muted"))
    files = [(f"jobs-to-schedule-{day.isoformat()}.txt", _jobs_text(title, lines))] if count else []
    _post(
        title=title,
        card_id="jobs-to-schedule",
        facts=[_fact("Day", format_day(day)), *facts, _rules_fact()],
        note=TO_SCHEDULE_NOTE,
        files=files,
        icon="info",
    )


SCHEDULE_NEXT = "Staff book the visit in Simpro. Redmen Ops does not book it."
GEAR_NOT_CHECKED = "Tools and gear"
AFTER_DUE = "The date asked for is after the due date"
NOBODY_FREE_AFTER_DUE = "Nobody is free in the days searched from the date asked for."


def _hours(value: float) -> str:
    return f"{value:g} h"


def schedule_card(job: Job, site_name: str, proposal: Proposal, *, asked_for: date | None = None) -> None:
    """The Scheduling crew's proposal for one job: a day and up to three technicians, or "by hand".

    `asked_for` is the date the client asked for in a reply: the card then says so."""
    due = format_day(job.due_date) if job.due_date is not None else "No due date"
    name = job.name  # cleaned by the crew; _post redacts every fact again
    skills = "checked" if proposal.qualifications_checked else "not checked (no list)"
    gear = [] if proposal.gear_checked else [_fact("Not checked yet", GEAR_NOT_CHECKED, "warn")]
    reschedule = (
        [
            _fact("For a new date the client asked for", format_day(asked_for)),
        ]
        if asked_for is not None
        else []
    )
    if proposal.after_due:
        reschedule.append(_fact("Check", AFTER_DUE, "warn"))
    if proposal.nobody_qualifies:
        title = "Schedule this job by hand"
        facts = [
            _fact("Job", name),
            _fact("Due", due),
            *reschedule,
            _fact("Why", "No technician has the skills, certificate or licence for this job."),
            _fact("Looked for", ", ".join(proposal.required) or "Nothing listed"),
            *gear,
            _fact("Next", "Schedule this job by hand in Simpro."),
        ]
    elif proposal.day is None:
        title = f"Schedule by hand: {site_name}"
        facts = [
            _fact("Job", name),
            _fact("Due", due),
            *reschedule,
            _fact(
                "Why", NOBODY_FREE_AFTER_DUE if proposal.after_due else "Nobody is free before the due date."
            ),
            _fact("Skills, certificate and licence", skills),
            *gear,
            _fact("Next", "Schedule this job by hand in Simpro."),
        ]
    else:
        title = f"Proposed technician: {site_name}"
        facts = [
            _fact("Job", name),
            _fact("Due", due),
            *reschedule,
            _fact("Proposed day", format_day(proposal.day)),
            *(
                _fact("Technician", f"{c.name} ({_hours(c.booked_hours)} already booked)")
                for c in proposal.candidates
            ),
            _fact("Checked", "Who is free that day"),
            _fact("Skills, certificate and licence", skills),
            *gear,
            _fact("Next", SCHEDULE_NEXT),
        ]
    _post(
        title=title,
        card_id=f"schedule-{job.id}",
        job=str(job.id),
        facts=[*facts, _rules_fact()],
        icon="decide",
    )


def do_not_book_card(visit: Visit) -> None:
    """Replaces the open proposal for a date the client asked for (same id) once the client declines, so
    staff do not book a declined job."""
    _post(
        title=f"Do not book: {visit.site_name}",
        card_id=f"schedule-{visit.job.id}",
        job=str(visit.job.id),
        facts=[
            _fact("Job", visit.job.name),
            _fact("Why", "The client declined the visit, so the proposed technician and day are not needed."),
            _fact("Next", "Do not book the proposed day in Simpro."),
            _rules_fact(),
        ],
        icon="stopped",
    )


def job_card(line: JobLine) -> None:
    """Everything Redmen Ops holds about one job."""
    facts = [
        _fact("Site", line.site_name),
        _fact("Job", line.name),
        _fact("Up to", f"{STATE_WORDS[line.state]}. {line.where}"),
        _fact("Issued", _short_day(line.issued)),
        _fact("Due", _short_day(line.due)),
    ]
    facts.extend(
        _fact(f"Visit {visit.visit_id}", f"{visit.technician}, {format_day(visit.day)}")
        for visit in line.visits[:BOARD_ROWS]
    )
    _post(
        title=f"Job {line.job_id}: {line.site_name}",
        card_id=f"job-{line.job_id}",
        job=str(line.job_id),
        facts=[*facts, _rules_fact()],
        icon="info",
    )


# ---- who asks for a report ----

LIST_LEVELS: dict[str, str] = {"This site": "site", "The whole client": "client", "This visit only": "visit"}
LIST_DOCUMENTS = ["Test sheet", "Service report"]
LIST_OFTEN = ["Every monthly test", "Every 6-month test", "Every annual test", "Every test", "Every visit"]
LIST_REMOVE_MAX = 5
_LEVEL_WORDS = {"site": "This site", "client": "The whole client", "visit": "This visit"}
NOT_ON_LIST = "Nobody asks for a test sheet or a service report here."
LIST_NOTE = "The list is kept by Redmen Ops. Nothing is changed in Simpro."


def request_words(entry: ReportRequest) -> str:
    """One entry in words, for example `This site: Test sheet, every monthly test`."""
    often = "" if entry.level == "visit" else f", {entry.when[0].lower()}{entry.when[1:]}"
    return f"{_LEVEL_WORDS[entry.level]}: {entry.document}{often}"


def _list_actions(visit: Visit, entries: Sequence[ReportRequest]) -> list[dict[str, Any]]:
    levels = [w for w, level in LIST_LEVELS.items() if level != "client" or visit.job.customer is not None]
    choice = {"kind": "choice", "required": True}
    add = {
        "decision": "add",
        "label": "Add to the list",
        "input": "fields",
        "fields": [
            {"key": "who", "label": "Who asks for it", "choices": levels, **choice},
            {"key": "document", "label": "What they ask for", "choices": LIST_DOCUMENTS, **choice},
            {
                "key": "often",
                "label": "How often",
                "choices": LIST_OFTEN,
                "hint": "Not used for one visit only",
                **choice,
            },
        ],
    }
    removes = [
        {"decision": f"remove_{e.id}", "label": f"Remove: {request_words(e)}", "input": "confirm"}
        for e in entries[:LIST_REMOVE_MAX]
    ]
    return [add, *removes]


def report_list_card(visit: Visit, entries: Sequence[ReportRequest], changed: str = "") -> None:
    """Who asks for a report at this visit's site. `changed` is what staff just did: the card then closes."""
    sid = visit.schedule.id
    facts = [_fact("Site", visit.site_name), _fact("Visit", str(sid)), _fact("Job", visit.job.name)]
    facts.append(_fact("Changed", changed))
    facts.extend(_fact("On the list", request_words(e)) for e in entries)
    if not entries:
        facts.append(_fact("On the list", NOT_ON_LIST))
    _post(
        title=f"Who asks for reports: {visit.site_name}",
        card_id=f"list-{sid}",
        job=str(visit.job.id),
        facts=[*facts, _rules_fact()],
        actions=[] if changed else _list_actions(visit, entries),
        note=LIST_NOTE,
        icon="done" if changed else "info",
    )
