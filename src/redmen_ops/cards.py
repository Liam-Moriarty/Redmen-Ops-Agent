"""The cards staff see in the Hub. Every word that reaches the Hub's `card` passes through `redact` here.

Cards hold words, facts, buttons and one text file; never a contact detail and never a button that writes.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from functools import lru_cache
from typing import Any

from redadair_hub_agent import card

from redmen_ops.clock import SYDNEY
from redmen_ops.domain.job_ref import DraftKind
from redmen_ops.domain.visit import Visit
from redmen_ops.drafting.notice_templates import format_day
from redmen_ops.guardrails.redact import redact
from redmen_ops.rules import Rules, load_rules
from redmen_ops.store.ledger import FieldNotes
from redmen_ops.watch.events import NOT_STEPS, STEP_NAMES, VisitEvent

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
        facts=[_clean_fact(f) for f in facts],
        actions=clean_actions,
        note=redact(note),
        files=clean_files,
        icon=icon,
    )


def _clock(when: Any) -> str:
    return str(when.astimezone(SYDNEY).strftime("%H:%M"))


def visit_facts(visit: Visit, rules: Rules) -> list[dict[str, str]]:
    technician = visit.technician_name + (" (contractor)" if visit.is_contractor else "")
    return [
        _fact("Site", visit.site_name),
        _fact("Day", format_day(visit.visit_day)),
        _fact("Technician", technician),
        _fact("Job", visit.job.name),
        _fact("Rules", rules.version, "muted"),
    ]


def progress_card(visit: Visit, events: list[VisitEvent], flags: list[str]) -> None:
    facts = visit_facts(visit, _rules())
    for event in sorted((e for e in events if e.kind not in NOT_STEPS), key=lambda e: e.occurred_at):
        value = format_day(event.day) if event.day is not None else _clock(event.occurred_at)
        facts.append(_fact(STEP_NAMES[event.kind], value))
    facts.extend(_fact("Check", flag, "warn") for flag in flags)
    sid = visit.schedule.id
    _post(
        title=f"{visit.technician_name}: {visit.site_name}",
        card_id=f"visit-{sid}",
        job=str(sid),
        facts=facts,
        icon="info",
    )


def draft_card(
    visit: Visit,
    kind: DraftKind,
    draft_id: int,
    text: str,
    passed: bool,
    problems: list[str],
    extra_facts: Sequence[dict[str, Any]] = (),
) -> None:
    sid = visit.schedule.id
    facts = [*visit_facts(visit, _rules()), *extra_facts, *(_fact("To check", p, "warn") for p in problems)]
    _post(
        title=f"{_TITLES[kind]}: {visit.site_name}",
        card_id=f"{kind.value}-{sid}",
        job=str(sid),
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
        title=f"Completed, but something is missing: {visit.site_name}",
        card_id=f"check-{sid}",
        job=str(sid),
        facts=facts,
        actions=MISSING_ACTIONS,
        note=MISSING_NOTE,
        icon="decide",
    )


def return_visit_card(visit: Visit, reason: str) -> None:
    """Replaces the "something is missing" card (same id) once staff say a return visit is needed."""
    sid = visit.schedule.id
    _post(
        title=f"Return visit needed: {visit.site_name}",
        card_id=f"check-{sid}",
        job=str(sid),
        facts=[
            *visit_facts(visit, _rules()),
            _fact("Why", reason),
            _fact("Next", "No report was drafted. Book the return visit in Simpro as usual."),
        ],
        icon="done",
    )


def stopped_card(title: str, why: str, job: str) -> None:
    schedule = job.split(":")[0]
    card_id = f"stopped-{schedule}" if schedule.isdigit() else ""
    _post(title=title, card_id=card_id, job=job, facts=[_fact("Why", why)], icon="stopped")


def info_card(visit: Visit, title: str, why: str) -> None:
    """A card that only tells staff something: no buttons, no file."""
    sid = visit.schedule.id
    _post(
        title=title,
        card_id=f"info-{sid}",
        job=str(sid),
        facts=[*visit_facts(visit, _rules()), _fact("Why", why)],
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
        title=f"{verdict}: {name}: {visit.site_name}",
        card_id=f"{kind.value}-{sid}",
        job=str(sid),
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
        title=f"Notes from site: {visit.site_name}",
        card_id=f"notes-{sid}",
        job=str(sid),
        facts=facts,
        icon="info",
    )
