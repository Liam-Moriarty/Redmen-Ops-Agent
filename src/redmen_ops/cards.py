"""The cards staff see in the Hub. Every word that reaches the Hub's `card` passes through `redact` here.

Cards hold words, facts, buttons and one text file; never a contact detail and never a button that writes.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from datetime import date
from functools import lru_cache
from typing import TYPE_CHECKING, Any

from redadair_hub_agent import card

from redmen_ops.clock import hhmm
from redmen_ops.domain.job_ref import DraftKind
from redmen_ops.domain.simpro_models import Job
from redmen_ops.domain.visit import Visit
from redmen_ops.drafting.notice_templates import format_day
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
    {"decision": "finished", "label": "The visit is finished", "input": "note"},
    {"decision": "return_visit", "label": "Needs a return visit", "input": "note"},
]

DRAFT_NOTE = "A draft only. Nothing is sent: staff send the email by hand."
MISSING_NOTE = "No report was drafted. Decide whether the visit is finished or needs a return visit."
NOTE_CHARS = 600

_TITLES = {
    DraftKind.VISIT_NOTICE: "Visit notice to approve",
    DraftKind.ON_THE_WAY: '"On the way" email to approve',
    DraftKind.NO_LONGER_ON_THE_WAY: '"No longer on the way" email to approve',
    DraftKind.VISIT_MOVED: '"Visit moved" email to approve',
    DraftKind.SERVICE_REPORT: "Service report to approve",
}
_FILE_STEMS = {
    DraftKind.VISIT_NOTICE: "visit-notice",
    DraftKind.ON_THE_WAY: "on-the-way",
    DraftKind.NO_LONGER_ON_THE_WAY: "no-longer-on-the-way",
    DraftKind.VISIT_MOVED: "visit-moved",
    DraftKind.SERVICE_REPORT: "service-report",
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
    icon: str = "",
) -> None:
    """The one place a card is handed to the kit. Titles, notes, facts, button labels, file names and the text
    of the files lose any email address or phone number first."""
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
        files=clean_files,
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
        icon="approve" if passed else "decide",
    )


def missing_card(visit: Visit, missing: list[str]) -> None:
    sid = visit.schedule.id
    facts = [*visit_facts(visit, _rules()), *(_fact("Missing", m, "warn") for m in missing)]
    _post(
        title=f"Completed, but something is missing: {visit.site_name}, {short_day(visit.visit_day)}",
        card_id=f"check-{sid}",
        job=str(visit.job.id),  # the Hub shows this as "Job ...": the Simpro job, not the visit
        facts=facts,
        actions=MISSING_ACTIONS,
        note=MISSING_NOTE,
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


DRAFT_ANYWAY = "draft_anyway"
NO_NOTICES_ACTIONS: list[dict[str, str]] = [{"decision": DRAFT_ANYWAY, "label": "Draft the notice anyway"}]


def no_notices_card(visit: Visit, line: str) -> None:
    """No visit notice was drafted because the notes say the client wants none. The line found is shown."""
    sid = visit.schedule.id
    _post(
        title=f"No notice email: {visit.site_name}, {short_day(visit.visit_day)}",
        card_id=f"no-notices-{sid}",
        job=str(visit.job.id),  # the Hub shows this as "Job ...": the Simpro job, not the visit
        facts=[
            *visit_facts(visit, _rules()),
            _fact("Why", "The client asked for no notices."),
            _fact("Found in the notes", line),
        ],
        actions=NO_NOTICES_ACTIONS,
        icon="decide",
    )


def call_ahead_card(visit: Visit, line: str | None) -> None:
    """Too late for a notice email: the technician or the OSA calls the client before going."""
    sid = visit.schedule.id
    _post(
        title=f"Call before going: {visit.site_name}, {short_day(visit.visit_day)}",
        card_id=f"call-{sid}",
        job=str(visit.job.id),  # the Hub shows this as "Job ...": the Simpro job, not the visit
        facts=[
            *visit_facts(visit, _rules()),
            _fact("Why", "It is too late for a notice email."),
            _fact("Next", "The technician or the OSA should call the client before going."),
            _fact("Call request in the notes", line or "None found"),
        ],
        icon="info",
    )


def closed_card(
    visit: Visit, kind: DraftKind, verdict: str, label: str, value: str, text: str | None = None
) -> None:
    """Replaces a draft's waiting card (same id) once staff have answered: one fact, no buttons.

    The draft text stays attached when `text` is given."""
    sid = visit.schedule.id
    name = _TITLES[kind].removesuffix(" to approve")
    files = [(f"{_FILE_STEMS[kind]}-{sid}.txt", text.encode("utf-8"))] if text is not None else []
    _post(
        title=f"{verdict}: {name}: {visit.site_name}, {short_day(visit.visit_day)}",
        card_id=f"{kind.value}-{sid}",
        job=str(visit.job.id),  # the Hub shows this as "Job ...": the Simpro job, not the visit
        facts=[*visit_facts(visit, _rules()), _fact(label, value)],
        files=files,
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
    return _fact(f"Job {line.job_id}", f"{site_and_name(line.site_name, line.name)}. {line.where}", tone)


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


SCHEDULE_CHECKED = "Who is free that day"
SCHEDULE_NOT_CHECKED = "Skills, tools and gear, certificates and licences"
SCHEDULE_NEXT = "Staff book the visit in Simpro. Redmen Ops does not book it."


def _hours(value: float) -> str:
    return f"{value:g} h"


def schedule_card(job: Job, site_name: str, proposal: Proposal) -> None:
    """The Scheduling crew's proposal for one job: a day and up to three technicians, or "by hand"."""
    due = format_day(job.due_date) if job.due_date is not None else "No due date"
    name = job.name  # cleaned by the crew; _post redacts every fact again
    if proposal.day is None:
        title = f"Schedule by hand: {site_name}"
        facts = [
            _fact("Job", name),
            _fact("Due", due),
            _fact("Why", "Nobody is free before the due date."),
            _fact("Next", "Schedule this job by hand in Simpro."),
        ]
    else:
        title = f"Proposed technician: {site_name}"
        facts = [
            _fact("Job", name),
            _fact("Due", due),
            _fact("Proposed day", format_day(proposal.day)),
            *(
                _fact("Technician", f"{c.name} ({_hours(c.booked_hours)} already booked)")
                for c in proposal.candidates
            ),
            _fact("Checked", SCHEDULE_CHECKED),
            _fact("Not checked yet", SCHEDULE_NOT_CHECKED, "warn"),
            _fact("Next", SCHEDULE_NEXT),
        ]
    _post(
        title=title,
        card_id=f"schedule-{job.id}",
        job=str(job.id),
        facts=[*facts, _rules_fact()],
        icon="decide",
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
