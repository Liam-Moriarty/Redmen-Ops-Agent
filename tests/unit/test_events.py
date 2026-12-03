from dataclasses import replace
from datetime import date, datetime

from helpers import FIXTURES, FixedClock, deps_at

from redmen_ops.deps import Deps, get_deps, set_deps
from redmen_ops.domain.job_ref import EventKind
from redmen_ops.domain.simpro_models import StaffRef
from redmen_ops.gateways.fixture_simpro import FixtureSimpro
from redmen_ops.watch.events import (
    VisitEvent,
    clear_event_cache,
    detect_events,
    find_for,
    is_real_technician,
)

BASE = date(2026, 12, 28)


def of(events: list[VisitEvent], schedule_id: int) -> list[VisitEvent]:
    return [e for e in events if e.schedule_id == schedule_id]


async def test_events_of_the_full_chain_in_order() -> None:
    kinds = [e.kind for e in of(await detect_events(deps_at("10:30")), 48213)]
    assert kinds == ["assigned", "travelling", "onsite", "field_notes", "completed"]


async def test_travelling_twice_is_one_event() -> None:
    events = of(await detect_events(deps_at("14:00")), 48214)
    travelling = [e for e in events if e.kind is EventKind.TRAVELLING]
    assert len(travelling) == 1 and travelling[0].occurred_at.strftime("%H:%M") == "07:50"
    assert len([e for e in events if e.kind is EventKind.ONSITE]) == 1


async def test_travelling_with_no_arrival_after_90_minutes_and_a_later_status_elsewhere_is_stopped() -> None:
    events = of(await detect_events(deps_at("10:30")), 48214)
    stopped = [e for e in events if e.kind is EventKind.STOPPED]
    assert len(stopped) == 1
    assert stopped[0].occurred_at.strftime("%H:%M") == "08:55"  # her next status, on another work order
    # a second Travelling and Onsite arrive later; the stop was still true, so it is still reported
    later = of(await detect_events(deps_at("14:00")), 48214)
    assert [e.kind for e in later].count(EventKind.STOPPED) == 1


async def test_travelling_with_no_arrival_alone_is_not_stopped() -> None:
    events = await detect_events(deps_at("11:30"))  # 48215 set off at 09:00 and nothing followed
    assert [e.kind for e in of(events, 48215)] == ["assigned", "travelling", "no_arrival"]
    assert not [e for e in events if e.kind is EventKind.STOPPED and e.schedule_id == 48215]


async def test_no_arrival_is_an_event_once_the_limit_has_passed() -> None:
    # 48215 set off at 09:00 (received 09:47); the limit is 90 minutes
    assert EventKind.NO_ARRIVAL not in [e.kind for e in of(await detect_events(deps_at("10:29")), 48215)]
    clear_event_cache()
    events = of(await detect_events(deps_at("10:35")), 48215)
    late = [e for e in events if e.kind is EventKind.NO_ARRIVAL]
    assert len(late) == 1
    assert late[0].occurred_at.strftime("%H:%M") == "10:30"  # set off + the limit
    clear_event_cache()
    again = of(await detect_events(deps_at("15:30")), 48215)
    assert [e.kind for e in again].count(EventKind.NO_ARRIVAL) == 1  # once per work order, however late


async def test_no_arrival_is_not_raised_after_an_arrival_or_a_stop() -> None:
    events = await detect_events(deps_at("15:30"))
    late = {e.schedule_id for e in events if e.kind is EventKind.NO_ARRIVAL}
    assert 48213 not in late  # arrived
    assert 48214 not in late  # stopped: the technician set off elsewhere
    assert late == {48215}


async def test_a_travelling_not_yet_90_minutes_old_is_not_stopped() -> None:
    events = await detect_events(deps_at("08:56"))  # 07:50 is 66 minutes old
    assert not [e for e in events if e.kind is EventKind.STOPPED]


async def test_a_moved_schedule_gives_a_moved_event_with_the_new_day() -> None:
    before = deps_at("07:00")
    assert not [e for e in await detect_events(before) if e.kind is EventKind.MOVED]
    after = deps_at("10:30", ledger=before.ledger)
    moved = [e for e in await detect_events(after) if e.kind is EventKind.MOVED]
    assert len(moved) == 1 and moved[0].schedule_id == 48217
    assert moved[0].day == date(2027, 1, 11)
    assert moved[0].occurred_at.strftime("%H:%M") == "07:30"


async def test_completed_before_onsite_synced_still_gives_both() -> None:
    deps = deps_at("10:30")
    simpro = deps.simpro
    original = simpro.list_mobile_status

    async def late_onsite(since: datetime):  # type: ignore[no-untyped-def]
        # hand the statuses back newest-synced first: the order must come from DateLogged, not arrival
        return sorted(await original(since), key=lambda s: s.date_synced, reverse=True)

    simpro.list_mobile_status = late_onsite  # type: ignore[method-assign]
    kinds = [e.kind for e in of(await detect_events(deps), 48213)]
    assert kinds == ["assigned", "travelling", "onsite", "field_notes", "completed"]


async def test_events_carry_when_they_were_pressed_and_when_they_were_seen() -> None:
    events = of(await detect_events(deps_at("10:00")), 48215)
    travelling = [e for e in events if e.kind is EventKind.TRAVELLING]
    assert len(travelling) == 1
    assert travelling[0].occurred_at.strftime("%H:%M:%S") == "09:00:00"
    assert travelling[0].seen_at.strftime("%H:%M:%S") == "09:47:00"


async def test_nothing_is_seen_before_it_is_synced() -> None:
    assert not [e for e in of(await detect_events(deps_at("09:30")), 48215) if e.kind is EventKind.TRAVELLING]


async def test_a_visit_with_a_blank_note_and_no_signature_has_no_field_notes() -> None:
    assert EventKind.FIELD_NOTES not in [e.kind for e in of(await detect_events(deps_at("10:30")), 48215)]
    assert EventKind.FIELD_NOTES in [e.kind for e in of(await detect_events(deps_at("11:30")), 48216)]


async def test_a_placeholder_technician_is_not_assigned() -> None:
    deps = deps_at("10:30")
    real = deps.simpro.list_schedules

    async def with_placeholder(day_from: date, day_to: date):  # type: ignore[no-untyped-def]
        found = await real(day_from, day_to)
        staff = found[0].staff.model_copy(update={"name": "A TESTING JOB"})
        return [found[0].model_copy(update={"staff": staff}), *found[1:]]

    deps.simpro.list_schedules = with_placeholder  # type: ignore[method-assign]
    first_id = (await real(BASE, BASE))[0].id
    assert EventKind.ASSIGNED not in [e.kind for e in of(await detect_events(deps), first_id)]


async def test_a_look_hands_over_the_time_critical_items_first() -> None:
    # the Hub starts at most 10 new items per look: setting off, a stop, no arrival and a move go first
    first = deps_at("07:00")
    await detect_events(first)
    set_deps(deps_at("10:35", ledger=first.ledger))
    try:
        items = await find_for(set(EventKind), lambda e: f"{e.schedule_id}:{e.kind}")
    finally:
        set_deps(None)
    critical = {"travelling", "stopped", "no_arrival", "moved"}
    kinds = [i["job"].split(":")[1] for i in items]
    assert {"travelling", "stopped", "no_arrival", "moved", "assigned", "field_notes"} <= set(kinds)
    last_critical = max(n for n, k in enumerate(kinds) if k in critical)
    first_other = min(n for n, k in enumerate(kinds) if k not in critical)
    assert last_critical < first_other


def test_the_placeholder_test_is_shared() -> None:
    assert is_real_technician(StaffRef(ID=1, Name="Daniel Reyes", Type="employee"))
    assert not is_real_technician(StaffRef(ID=1, Name="A TESTING JOB", Type="employee"))
    assert not is_real_technician(StaffRef(ID=1, Name="Crane 2", Type="plant"))


async def test_events_are_sorted_by_when_they_happened_then_schedule() -> None:
    events = await detect_events(deps_at("15:30"))
    assert events == sorted(events, key=lambda e: (e.occurred_at, e.schedule_id))


async def test_the_result_is_cached_for_30_seconds_of_clock_time() -> None:
    deps = deps_at("10:30")
    calls = 0
    original = deps.simpro.list_schedules

    async def counting(day_from: date, day_to: date):  # type: ignore[no-untyped-def]
        nonlocal calls
        calls += 1
        return await original(day_from, day_to)

    deps.simpro.list_schedules = counting  # type: ignore[method-assign]
    await detect_events(deps)
    await detect_events(deps)
    assert calls == 1
    clear_event_cache()
    await detect_events(deps)
    assert calls == 2


class Movable(FixedClock):
    def go_to(self, hhmm: str) -> None:
        self._now = FixedClock(BASE, hhmm).now()


async def test_the_cache_expires_with_the_clock() -> None:
    clock = Movable(BASE, "10:30")
    deps = replace(deps_at("10:30"), clock=clock, simpro=FixtureSimpro(FIXTURES, clock=clock, anchor=BASE))
    calls = 0
    original = deps.simpro.list_schedules

    async def counting(day_from: date, day_to: date):  # type: ignore[no-untyped-def]
        nonlocal calls
        calls += 1
        return await original(day_from, day_to)

    deps.simpro.list_schedules = counting  # type: ignore[method-assign]
    await detect_events(deps)
    clock.go_to("10:30")
    await detect_events(deps)
    assert calls == 1
    clock.go_to("10:31")  # 60 seconds later
    await detect_events(deps)
    assert calls == 2


def test_set_deps_replaces_and_clears() -> None:
    deps: Deps = deps_at("10:30")
    set_deps(deps)
    try:
        assert get_deps() is deps
    finally:
        set_deps(None)
