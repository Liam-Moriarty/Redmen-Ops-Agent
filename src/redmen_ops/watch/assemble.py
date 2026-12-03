"""Builds one `Visit` from the read-only records.

This is the single place where free text from Simpro and Redadair Forms is cleaned and redacted (clean_text,
then redact) and where contact details are dropped, so nothing downstream ever holds them. The site's private
notes are never read.
"""

from __future__ import annotations

from datetime import datetime, time

from redmen_ops.clock import SYDNEY
from redmen_ops.deps import Deps
from redmen_ops.domain.forms_models import TestForm
from redmen_ops.domain.simpro_models import Contact, Job, MobileStatusLog, Schedule
from redmen_ops.domain.visit import Visit
from redmen_ops.guardrails.redact import redact
from redmen_ops.guardrails.untrusted import clean_text

_NO_CONTACT = "the site contact"


def safe_text(raw: str, max_chars: int = 2000) -> str:
    """Plain text from a record, contact details removed (always clean_text, then redact)."""
    return redact(clean_text(raw, max_chars))


def _without_details(contact: Contact | None) -> Contact | None:
    if contact is None:
        return None
    return contact.model_copy(
        update={
            "email": "",
            "cell_phone": "",
            "given_name": safe_text(contact.given_name),
            "family_name": safe_text(contact.family_name),
        }
    )


def _same_visit(status: MobileStatusLog, schedule: Schedule) -> bool:
    ref = status.work_order
    return (
        ref.project_id == schedule.job_id
        and ref.cost_center_id == schedule.cost_center_id
        and status.staff.id == schedule.staff.id
        and status.date_logged.astimezone(SYDNEY).date() == schedule.date
    )


def _clean_form(form: TestForm) -> TestForm:
    items = [
        item.model_copy(
            update={
                "asset_name": safe_text(item.asset_name),
                "location": safe_text(item.location),
                "notes": safe_text(item.notes),
            }
        )
        for item in form.items
    ]
    return form.model_copy(update={"items": items})


def _clean_job(job: Job) -> Job:
    return job.model_copy(
        update={
            "name": safe_text(job.name),
            "description": safe_text(job.description),
            "notes": safe_text(job.notes),
            "site_contact": _without_details(job.site_contact),
            "customer_contact": _without_details(job.customer_contact),
        }
    )


async def assemble_visit(schedule_id: int, deps: Deps) -> Visit | None:
    schedule = await deps.simpro.get_schedule(schedule_id)
    if schedule is None:
        return None
    job = await deps.simpro.get_job(schedule.job_id)
    if job is None:
        return None
    site = await deps.simpro.get_site(job.site.id)

    # the contact the notice goes to: the site contact, else the customer's contact
    contact = job.site_contact or job.customer_contact
    contact_name = _NO_CONTACT
    given = ""
    if contact is not None:
        given = safe_text(contact.given_name)
        full = safe_text(f"{contact.given_name} {contact.family_name}")
        contact_name = full or _NO_CONTACT

    day_start = datetime.combine(schedule.date, time.min, tzinfo=SYDNEY)
    statuses = tuple(
        sorted(
            (s for s in await deps.simpro.list_mobile_status(day_start) if _same_visit(s, schedule)),
            key=lambda s: (s.date_logged, s.id),
        )
    )

    work_order = await deps.simpro.get_work_order(schedule)
    work_note = ""
    visible = False
    photos: tuple[str, ...] = ()
    tech_signed = customer_signed = False
    if work_order is not None:
        work_note = safe_text(work_order.description_notes)
        visible = work_order.description_notes_customer_visible
        work_order = work_order.model_copy(update={"description_notes": work_note})
        photos = tuple(safe_text(a.filename) for a in await deps.simpro.list_attachments(work_order.id))
        signatures = await deps.simpro.get_signatures(work_order.id)
        if signatures is not None:
            tech_signed = bool(signatures.technician)
            customer_signed = bool(signatures.client)

    form = await deps.forms.get_test_form(job.id, schedule.date)
    absences = await deps.simpro.list_activity_schedules(schedule.staff.id, schedule.date)
    sick_names = {n.lower() for n in deps.rules.sick_activity_names}
    off_sick = any(a.activity_name.lower() in sick_names for a in absences)

    return Visit(
        schedule=schedule,
        job=_clean_job(job),
        visit_day=schedule.date,
        site_name=safe_text(site.name if site is not None else job.site.name),
        contact_name=contact_name,
        contact_given_name=given,
        has_contact_email=bool(contact is not None and contact.email.strip()),
        technician_name=schedule.staff.name,
        is_contractor=schedule.staff.type == "contractor",
        job_kind=deps.rules.job_kind_of(job),
        statuses=statuses,
        work_order=work_order,
        work_note=work_note,
        work_note_customer_visible=visible,
        photo_names=photos,
        technician_signed=tech_signed,
        customer_signed=customer_signed,
        form=_clean_form(form) if form is not None else None,
        off_sick=off_sick,
        access_notes=safe_text(site.public_notes) if site is not None else "",
    )
