"""One booked visit, as the crews see it. It holds no email address and no phone number, and its free text is
already cleaned and redacted."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from redmen_ops.domain.forms_models import TestForm
from redmen_ops.domain.simpro_models import Job, MobileStatusLog, Schedule, WorkOrder


@dataclass(frozen=True)
class Visit:
    schedule: Schedule
    job: Job
    visit_day: date
    site_name: str
    contact_name: str
    contact_given_name: str
    has_contact_email: bool
    technician_name: str
    is_contractor: bool
    job_kind: str
    statuses: tuple[MobileStatusLog, ...]
    work_order: WorkOrder | None
    work_note: str
    work_note_customer_visible: bool
    photo_names: tuple[str, ...]
    technician_signed: bool
    customer_signed: bool
    form: TestForm | None
    off_sick: bool
    access_notes: str
