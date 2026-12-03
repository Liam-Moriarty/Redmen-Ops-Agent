"""Visit watch crew: keeps one progress card per visit up to date. No model, no writes."""

from __future__ import annotations

from datetime import timedelta

from redadair_hub_agent import CrewJob, CrewResult, step

from redmen_ops.cards import progress_card, stopped_card
from redmen_ops.clock import SYDNEY
from redmen_ops.crews.common import log_failure, tell_staff_it_failed
from redmen_ops.deps import get_deps
from redmen_ops.domain.job_ref import BadJobRef, EventKind, JobRef
from redmen_ops.domain.visit import Visit
from redmen_ops.logging_config import get_logger
from redmen_ops.watch.assemble import assemble_visit
from redmen_ops.watch.events import VisitEvent, detect_events, find_for

log = get_logger(__name__)

WATCHED = {
    EventKind.ASSIGNED,
    EventKind.TRAVELLING,
    EventKind.ONSITE,
    EventKind.FIELD_NOTES,
    EventKind.COMPLETED,
    EventKind.MOVED,
    EventKind.STOPPED,
}


def _to_what(event: VisitEvent) -> str:
    base = f"{event.schedule_id}:{event.kind}"
    return f"{base}:{event.day.isoformat()}" if event.kind == EventKind.MOVED and event.day else base


async def find() -> list[dict[str, str]]:
    return await find_for(WATCHED, _to_what)


def _hhmm(when: object) -> str:
    return str(when.astimezone(SYDNEY).strftime("%H:%M"))  # type: ignore[attr-defined]


def _flags(visit: Visit, events: list[VisitEvent]) -> list[str]:
    deps = get_deps()
    rules = deps.rules
    flags: list[str] = []
    set_off = next((e for e in events if e.kind == EventKind.TRAVELLING), None)
    if set_off is not None:
        arrived = any(
            s.status_name == "Onsite" and s.date_logged > set_off.occurred_at for s in visit.statuses
        )
        waited = deps.clock.now() - set_off.occurred_at
        stopped = any(e.kind == EventKind.STOPPED for e in events)
        if not arrived and not stopped and waited >= timedelta(minutes=rules.no_arrival_minutes):
            flags.append(f"No arrival recorded {rules.no_arrival_minutes} minutes after setting off")
        if set_off.seen_at - set_off.occurred_at >= timedelta(minutes=rules.stale_status_minutes):
            flags.append(f"Set off at {_hhmm(set_off.occurred_at)}, received at {_hhmm(set_off.seen_at)}")
    if visit.off_sick and any(e.kind == EventKind.COMPLETED for e in events):
        flags.append("Marked completed, but the technician was marked off sick that day")
    return flags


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
        events = [e for e in await detect_events(deps) if e.schedule_id == ref.schedule_id]
        progress_card(visit, events, _flags(visit, events))
        return CrewResult("done", "The progress card for this visit is up to date.", fingerprint=job.job)
    except Exception as error:
        log_failure(log, "visit watch", error)
        tell_staff_it_failed(visit, job.job, log)
        return CrewResult("failed", "Something went wrong reading this visit. Nothing was changed.")
