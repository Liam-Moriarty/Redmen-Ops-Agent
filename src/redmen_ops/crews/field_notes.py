"""Field notes crew: collects the work note, photos, signatures and test form of a visit. No model."""

from __future__ import annotations

from datetime import UTC

from redadair_hub_agent import CrewJob, CrewResult, step

from redmen_ops.cards import field_notes_card, stopped_card
from redmen_ops.crews.common import log_failure, tell_staff_it_failed
from redmen_ops.deps import get_deps
from redmen_ops.domain.job_ref import BadJobRef, EventKind, JobRef
from redmen_ops.domain.visit import Visit
from redmen_ops.logging_config import get_logger
from redmen_ops.store.ledger import FieldNotes
from redmen_ops.watch.assemble import assemble_visit
from redmen_ops.watch.events import find_for

log = get_logger(__name__)


async def find() -> list[dict[str, str]]:
    return await find_for({EventKind.FIELD_NOTES}, lambda e: f"{e.schedule_id}:field_notes")


async def run(job: CrewJob) -> CrewResult:
    try:
        ref = JobRef.parse(job.job)
    except BadJobRef:
        return CrewResult("failed", "That is not a visit this crew knows.")
    visit: Visit | None = None
    try:
        step("Reading the visit")
        deps = get_deps()
        visit = await assemble_visit(ref.schedule_id, deps)
        if visit is None:
            stopped_card("This visit is no longer booked", "It may have been cancelled or moved.", job.job)
            return CrewResult("done", "The visit is no longer booked.")
        notes = FieldNotes(
            work_note=visit.work_note,
            customer_visible=visit.work_note_customer_visible,
            photo_names=visit.photo_names,
            technician_signed=visit.technician_signed,
            customer_signed=visit.customer_signed,
            form=visit.form,
            collected_at=deps.clock.now().astimezone(UTC),
        )
        deps.ledger.save_field_notes(ref.schedule_id, notes)
        field_notes_card(visit, notes)
        return CrewResult("done", "The notes from site are collected.", fingerprint=job.job)
    except Exception as error:
        log_failure(log, "field notes", error)
        tell_staff_it_failed(visit, job.job, log)
        return CrewResult("failed", "Something went wrong reading this visit. Nothing was changed.")
