"""What has happened on the visits, read from Simpro: the core of the Visit watch crew. No model, no writes.

Events are facts with two times: `occurred_at` (when it happened, e.g. when the technician pressed the button)
and `seen_at` (when Simpro had it). The consumer decides what to do and keeps its own once-only claim.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import TYPE_CHECKING

from redmen_ops.clock import SYDNEY, hhmm
from redmen_ops.domain.job_ref import EventKind
from redmen_ops.domain.simpro_models import MobileStatusLog, Schedule, StaffRef, status_belongs_to

if TYPE_CHECKING:
    from redmen_ops.deps import Deps

log = logging.getLogger(__name__)

CACHE_SECONDS = 30
_PLACEHOLDER = re.compile(r"A [A-Z]{2,}(?: |$)")  # Redmen's stand-in technicians, e.g. "A TESTING JOB"
_STATUS_KIND = {
    "Travelling": EventKind.TRAVELLING,
    "Onsite": EventKind.ONSITE,
    "Completed": EventKind.COMPLETED,
}


@dataclass(frozen=True)
class VisitEvent:
    kind: EventKind
    schedule_id: int
    occurred_at: datetime
    seen_at: datetime
    day: date | None = None


_cache: tuple[object, datetime, list[VisitEvent]] | None = None


def clear_event_cache() -> None:
    global _cache
    _cache = None


def is_real_technician(staff: StaffRef) -> bool:
    """A person (employee or contractor), not one of Redmen's stand-ins. The one test for "a technician is
    booked": the look uses it before a visit notice, and so does the Captain's `ask_crew`."""
    return staff.type in ("employee", "contractor") and not _PLACEHOLDER.match(staff.name)


def _schedule_of(status: MobileStatusLog, schedules: list[Schedule]) -> Schedule | None:
    return next((schedule for schedule in schedules if status_belongs_to(status, schedule)), None)


def _stopped(
    travelling: MobileStatusLog,
    on_work_order: list[MobileStatusLog],
    all_today: list[MobileStatusLog],
    now: datetime,
    no_arrival: timedelta,
) -> MobileStatusLog | None:
    """The later status elsewhere that shows this Travelling was dropped, or None."""
    if now - travelling.date_logged < no_arrival:
        return None
    elsewhere = sorted(
        (
            s
            for s in all_today
            if s.staff.id == travelling.staff.id
            and s.work_order.id != travelling.work_order.id
            and s.date_logged > travelling.date_logged
        ),
        key=lambda s: (s.date_logged, s.id),
    )
    if not elsewhere:
        return None
    later = elsewhere[0]
    arrived = any(
        s.status_name == "Onsite" and travelling.date_logged < s.date_logged < later.date_logged
        for s in on_work_order
    )
    return None if arrived else later


def stops_of(
    on_work_order: Sequence[MobileStatusLog],
    all_today: list[MobileStatusLog],
    now: datetime,
    no_arrival: timedelta,
) -> list[MobileStatusLog]:
    """The statuses elsewhere that show a trip to this visit was dropped, in time order. The one rule for the
    progress card, the job board and the chat."""
    group = list(on_work_order)
    found = [
        later
        for travelling in group
        if travelling.status_name == "Travelling"
        and (later := _stopped(travelling, group, all_today, now, no_arrival)) is not None
    ]
    return sorted({s.id: s for s in found}.values(), key=lambda s: (s.date_logged, s.id))


def _no_arrival(on_work_order: list[MobileStatusLog], now: datetime, limit: timedelta) -> datetime | None:
    """When the limit passed for the first Travelling with no Onsite after it, or None. One per work order, so
    a technician who sets off and does nothing else still raises a new item for the look."""
    for travelling in (s for s in on_work_order if s.status_name == "Travelling"):
        arrived = any(
            s.status_name == "Onsite" and s.date_logged > travelling.date_logged for s in on_work_order
        )
        if not arrived and now - travelling.date_logged >= limit:
            return travelling.date_logged + limit
    return None


async def _detect(deps: Deps) -> list[VisitEvent]:
    now = deps.clock.now().astimezone(SYDNEY)
    today = now.date()
    schedules = await deps.simpro.list_schedules(today, today + timedelta(days=deps.rules.watch_days_ahead))
    events: list[VisitEvent] = []

    for schedule in schedules:
        if is_real_technician(schedule.staff):
            events.append(
                VisitEvent(EventKind.ASSIGNED, schedule.id, schedule.date_modified, schedule.date_modified)
            )
        first_day = deps.ledger.first_seen_day(schedule.id, schedule.date)
        if first_day != schedule.date:
            events.append(
                VisitEvent(
                    EventKind.MOVED,
                    schedule.id,
                    schedule.date_modified,
                    schedule.date_modified,
                    schedule.date,
                )
            )
        order = await deps.simpro.get_work_order(schedule)
        if order is not None:
            signatures = await deps.simpro.get_signatures(order.id)
            # an empty signature record (both blank) is what Simpro holds before anyone has signed
            signed = signatures is not None and bool(signatures.technician or signatures.client)
            if order.description_notes.strip() or signed:
                events.append(
                    VisitEvent(EventKind.FIELD_NOTES, schedule.id, order.date_modified, order.date_modified)
                )

    day_start = datetime.combine(today, time.min, tzinfo=SYDNEY)
    statuses = sorted(await deps.simpro.list_mobile_status(day_start), key=lambda s: (s.date_logged, s.id))
    by_order: dict[int, list[MobileStatusLog]] = {}
    for status in statuses:
        by_order.setdefault(status.work_order.id, []).append(status)

    no_arrival = timedelta(minutes=deps.rules.no_arrival_minutes)
    for group in by_order.values():
        owner = _schedule_of(group[0], schedules)
        if owner is None:
            continue
        schedule_id = owner.id
        for name, kind in _STATUS_KIND.items():
            first = next((s for s in group if s.status_name == name), None)
            if first is not None:
                events.append(VisitEvent(kind, schedule_id, first.date_logged, first.date_synced))
        stops = stops_of(group, statuses, now, no_arrival)
        if stops:
            first_stop = stops[0]
            events.append(
                VisitEvent(EventKind.STOPPED, schedule_id, first_stop.date_logged, first_stop.date_synced)
            )
        late = None if stops else _no_arrival(group, now, no_arrival)
        if late is not None:
            events.append(VisitEvent(EventKind.NO_ARRIVAL, schedule_id, late, late))

    # CANCELLED is not detected in Phase 1: the made-up records have no deleted schedule to read.
    log.info("visit events detected: %d", len(events))
    return sorted(events, key=lambda e: (e.occurred_at, e.schedule_id))


STEP_NAMES = {
    EventKind.ASSIGNED: "Technician booked",
    EventKind.TRAVELLING: "Set off",
    EventKind.ONSITE: "Arrived",
    EventKind.FIELD_NOTES: "Notes and signatures",
    EventKind.COMPLETED: "Completed",
    EventKind.MOVED: "Visit moved",
    EventKind.CANCELLED: "Visit cancelled",
    EventKind.STOPPED: "No longer on the way",
    EventKind.NO_ARRIVAL: "No arrival recorded",
}
# Kinds that are checks on a visit, not steps of it: the progress card shows them as a flag only.
NOT_STEPS = frozenset({EventKind.NO_ARRIVAL})


# The Hub starts at most 10 new items per look, so these go first: they lose their worth within the hour.
TIME_CRITICAL = frozenset({EventKind.TRAVELLING, EventKind.STOPPED, EventKind.NO_ARRIVAL, EventKind.MOVED})


async def find_for(kinds: set[EventKind], to_what: Callable[[VisitEvent], str]) -> list[dict[str, str]]:
    """The items a look hands to a crew: one per detected event of those kinds, no repeats. The time-critical
    kinds come first, then the rest; each part in the order the events happened."""
    from redmen_ops.deps import get_deps

    events = await detect_events(get_deps())
    ordered = sorted(events, key=lambda e: (e.kind not in TIME_CRITICAL, e.occurred_at, e.schedule_id))
    items: list[dict[str, str]] = []
    seen: set[str] = set()
    for event in ordered:
        if event.kind not in kinds:
            continue
        job = to_what(event)
        if job in seen:
            continue
        seen.add(job)
        items.append({"job": job, "why": f"{STEP_NAMES[event.kind]} at {hhmm(event.occurred_at)}"})
    return items


async def detect_events(deps: Deps) -> list[VisitEvent]:
    """What has happened on the visits in the watch window. Cached for 30 seconds of clock time."""
    global _cache
    now = deps.clock.now()
    if _cache is not None:
        owner, stored_at, events = _cache
        if owner is deps and timedelta(0) <= now - stored_at < timedelta(seconds=CACHE_SECONDS):
            return list(events)
    events = await _detect(deps)
    _cache = (deps, now, events)
    return list(events)
