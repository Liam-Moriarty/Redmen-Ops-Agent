"""The check of a completed visit. Completed does not prove the work was done, so before a report is
drafted this lists what the visit is missing, in plain words for staff. An empty list means a report
may be drafted."""

from __future__ import annotations

from redmen_ops.domain.visit import Visit
from redmen_ops.rules import Rules

NO_SHEET = "There is no photo of the test sheet on the job."


def check_completed_visit(visit: Visit, rules: Rules, sheet_found: bool | None = None) -> list[str]:
    """`sheet_found` is given when the technician's test sheet goes to the client: the photo of the sheet is
    then what the visit needs, in place of the test form."""
    missing: list[str] = []
    if not any(s.status_name == "Onsite" for s in visit.statuses):
        missing.append("No arrival on site was recorded.")
    if not visit.work_note.strip():
        missing.append("No work note was written.")
    if not visit.technician_signed:
        missing.append("The technician did not sign.")
    if not visit.customer_signed:
        missing.append("The customer did not sign.")
    kind = rules.job_kinds.get(visit.job_kind)
    if sheet_found is not None:
        if not sheet_found:
            missing.append(NO_SHEET)
    elif kind is not None and kind.needs_test_form and (visit.form is None or not visit.form.items):
        missing.append("The test form has not been filled in.")
    if visit.off_sick:
        missing.append("The technician was marked off sick that day.")
    return missing
