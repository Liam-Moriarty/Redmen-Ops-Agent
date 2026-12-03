"""The service report skeleton. Code writes every line except the two wording fields."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, field_validator

from redmen_ops.domain.visit import Visit
from redmen_ops.drafting.common_rules import HEADER, SIGN_OFF
from redmen_ops.drafting.notice_templates import format_day
from redmen_ops.guardrails.redact import redact
from redmen_ops.guardrails.untrusted import clean_text

WORDING_MAX_CHARS = 1200
NOTHING_FURTHER = "Nothing further."
NO_NOTE = "No work note was written."

H_REPORT = "SERVICE REPORT"
H_WORK = "WORK COMPLETED"
H_STILL = "STILL TO DO"
H_TESTS = "TEST RESULTS"
H_PHOTOS = "PHOTOS"
H_SIGNED = "SIGNED"


class ReportWording(BaseModel):
    """The two fields a model may write. Cleaned, stripped of contact details and capped on the way in."""

    model_config = ConfigDict(frozen=True)

    work_completed: str
    still_to_do: str

    @field_validator("work_completed", "still_to_do")
    @classmethod
    def _clean(cls, value: str) -> str:
        cleaned = redact(clean_text(value, max_chars=WORDING_MAX_CHARS))
        # a removed address is replaced by a longer mark, so cap again
        return clean_text(cleaned, max_chars=WORDING_MAX_CHARS)


def raw_wording(visit: Visit) -> ReportWording:
    """The technician's cleaned note as it stands, for when no model is available."""
    note = visit.work_note.strip()
    return ReportWording(work_completed=note or NO_NOTE, still_to_do=NOTHING_FURTHER)


def to_line(visit: Visit) -> str:
    return f"To: [{visit.contact_name}, {visit.site_name}]"


def subject_line(visit: Visit) -> str:
    return f"Subject: Service report for {format_day(visit.visit_day)} - {visit.site_name}"


def identity_lines(visit: Visit) -> list[str]:
    technician = visit.technician_name + (" (contractor)" if visit.is_contractor else "")
    return [
        f"Site: {visit.site_name}",
        f"Visit date: {format_day(visit.visit_day)}",
        f"Technician: {technician}",
    ]


def result_lines(visit: Visit) -> list[str]:
    """One line per item of the test form, in form order. Empty when there is no form or no items."""
    if visit.form is None:
        return []
    return [
        f"{i.asset_name} - {i.location}: {i.result}" if i.location else f"{i.asset_name}: {i.result}"
        for i in visit.form.items
    ]


def photo_lines(visit: Visit) -> list[str]:
    n = len(visit.photo_names)
    if n == 0:
        return ["No photos."]
    return [f"{n} {'photo' if n == 1 else 'photos'}: {', '.join(visit.photo_names)}"]


def signed_lines(visit: Visit) -> list[str]:
    return [
        f"Technician: {'yes' if visit.technician_signed else 'no'}",
        f"Customer: {'yes' if visit.customer_signed else 'no'}",
    ]


def build_report(visit: Visit, wording: ReportWording) -> str:
    """The report text. No trailing newline."""
    still = wording.still_to_do.strip() or NOTHING_FURTHER
    work = wording.work_completed.strip() or NO_NOTE
    sections = [
        [HEADER, to_line(visit), subject_line(visit)],
        [H_REPORT, *identity_lines(visit)],
        [H_WORK, work],
        [H_STILL, still],
    ]
    results = result_lines(visit)
    if results:
        sections.append([H_TESTS, *results])
    sections.append([H_PHOTOS, *photo_lines(visit)])
    sections.append([H_SIGNED, *signed_lines(visit)])
    sections.append(SIGN_OFF.split("\n"))
    return "\n\n".join("\n".join(s) for s in sections)
