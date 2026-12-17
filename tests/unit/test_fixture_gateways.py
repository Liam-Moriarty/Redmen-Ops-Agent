import json
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

import redmen_ops
from redmen_ops.clock import SYDNEY, OffsetClock
from redmen_ops.deps import Deps
from redmen_ops.domain.job_ref import EventKind
from redmen_ops.gateways import factory
from redmen_ops.gateways.fixture_forms import FixtureForms
from redmen_ops.gateways.fixture_simpro import FixtureSimpro
from redmen_ops.gateways.ports import SimproReader
from redmen_ops.rules import load_rules
from redmen_ops.settings import reset_settings
from redmen_ops.store.ledger import Ledger
from redmen_ops.watch.events import clear_event_cache, detect_events

FIXTURES = Path(redmen_ops.__file__).parent / "fixtures"
DAY = date(2026, 12, 28)
MIDNIGHT = datetime(2026, 12, 28, 0, 0, tzinfo=SYDNEY)


class Fixed:
    def __init__(self, day: date, hhmm: str) -> None:
        h, m = hhmm.split(":")
        self._now = datetime(day.year, day.month, day.day, int(h), int(m), tzinfo=SYDNEY)

    def now(self) -> datetime:
        return self._now


def at(hhmm: str, day: date = DAY) -> FixtureSimpro:
    return FixtureSimpro(FIXTURES, clock=Fixed(day, hhmm), anchor=day)


async def test_fixture_reader_hides_what_has_not_happened_yet() -> None:
    statuses = await at("08:45").list_mobile_status(since=MIDNIGHT)
    assert [s.status_name for s in statuses] == ["Travelling", "Travelling"]  # 48214 at 07:50, 48213 at 08:41


async def test_a_late_synced_status_appears_at_its_synced_time() -> None:
    early = [s for s in await at("09:30").list_mobile_status(MIDNIGHT) if s.work_order.id == 66122]
    later = [s for s in await at("09:50").list_mobile_status(MIDNIGHT) if s.work_order.id == 66122]
    assert early == [] and len(later) == 1


async def test_since_filters_on_the_synced_time() -> None:
    since = datetime(2026, 12, 28, 10, 0, tzinfo=SYDNEY)
    got = await at("11:30").list_mobile_status(since)
    assert got and all(s.date_synced >= since for s in got)
    assert got == sorted(got, key=lambda s: s.date_synced)


async def test_a_missing_record_is_none() -> None:
    simpro = at("23:00")
    assert await simpro.get_schedule(1) is None
    assert await simpro.get_job(1) is None
    assert await simpro.get_site(1) is None
    assert await simpro.list_attachments(1) == []
    assert await simpro.get_signatures(1) is None
    assert await FixtureForms(FIXTURES, DAY).get_test_form(1, DAY) is None


async def test_plain_lookups() -> None:
    simpro = at("07:00")
    schedule = await simpro.get_schedule(48213)
    assert schedule and schedule.staff.name == "Daniel Reyes"
    job = await simpro.get_job(schedule.job_id)
    assert job and job.name.startswith("Monthly fire detection")
    assert (await simpro.get_site(job.site.id)) is not None


async def test_the_employees_are_listed() -> None:
    employees = await at("07:00").list_employees()
    assert [e.id for e in employees] == [12, 27, 28, 29, 30, 31, 32, 33, 34]
    assert "PrimaryContact" not in repr(employees) and "0400" not in repr(employees)


def test_the_reader_has_no_customer_lookup() -> None:
    # nothing reads a customer record: the method, its route and its model are gone
    assert not hasattr(at("07:00"), "get_customer")
    assert not hasattr(SimproReader, "get_customer")


def test_the_reader_does_not_keep_the_private_notes_in_memory() -> None:
    raw = json.loads((FIXTURES / "simpro" / "sites.json").read_text(encoding="utf-8"))
    private = [s["PrivateNotes"] for s in raw if s.get("PrivateNotes")]
    assert private  # the made-up sites carry the key, as Simpro has it
    held = repr(vars(at("07:00")))
    assert "PrivateNotes" not in held and "private_notes" not in held
    assert not [p for p in private if p in held]


async def test_list_schedules_is_inclusive_sorted_and_jobs_only() -> None:
    simpro = at("07:00")
    got = await simpro.list_schedules(DAY, DAY + timedelta(days=2))
    assert [s.id for s in got] == [48213, 48214, 48215, 48216, 48217, 48218, 48220, 48221, 48222, 48219]
    assert all(s.type == "job" for s in got)
    only_day = await simpro.list_schedules(DAY + timedelta(days=2), DAY + timedelta(days=2))
    assert [s.id for s in only_day] == [48219]


async def test_the_moved_visit_shows_its_old_date_until_it_is_moved() -> None:
    before = at("07:29")
    old = await before.get_schedule(48217)
    assert old and old.date == DAY
    assert old.blocks[0].iso_start == datetime(2026, 12, 28, 9, 0, tzinfo=SYDNEY)
    assert 48217 in [s.id for s in await before.list_schedules(DAY, DAY)]
    after = at("07:30")
    new = await after.get_schedule(48217)
    assert new and new.date == date(2027, 1, 11)
    assert new.blocks[0].iso_start.date() == date(2027, 1, 11)
    assert 48217 not in [s.id for s in await after.list_schedules(DAY, DAY)]
    assert 48217 in [s.id for s in await after.list_schedules(date(2027, 1, 11), date(2027, 1, 11))]


async def test_the_moved_visit_follows_the_anchor() -> None:
    anchor = date(2027, 3, 1)
    old = await at("07:00", anchor).get_schedule(48217)
    assert old and old.date == anchor
    moved = await at("08:00", anchor).get_schedule(48217)
    assert moved and moved.date == anchor + timedelta(days=14)


async def test_a_work_order_exists_once_it_has_a_visible_status() -> None:
    schedule = await at("07:00").get_schedule(48213)
    assert schedule
    assert await at("08:40").get_work_order(schedule) is None
    started = await at("08:42").get_work_order(schedule)
    assert started and started.id == 66120 and started.description_notes == ""
    assert await at("10:19").get_signatures(66120) is None
    done = await at("10:21").get_work_order(schedule)
    assert done and "Zone 3" in done.description_notes
    sigs = await at("10:21").get_signatures(66120)
    assert sigs and sigs.technician and sigs.client


async def test_the_work_order_is_the_one_of_that_visit_and_technician() -> None:
    simpro = at("23:00")
    first = await simpro.get_schedule(48218)
    second = await simpro.get_schedule(48219)
    assert first and second
    wo = await simpro.get_work_order(first)
    assert wo and wo.id == 66124
    assert await simpro.get_work_order(second) is None


async def test_attachments_appear_when_added() -> None:
    assert await at("09:10").list_attachments(66120) == []
    one = await at("09:30").list_attachments(66120)
    assert [a.filename for a in one] == ["panel-before.jpg"]
    all_three = await at("11:00").list_attachments(66120)
    assert [a.filename for a in all_three] == ["panel-before.jpg", "panel-after.jpg", "test-sheet-20417.jpg"]


async def test_leave_is_planned_ahead_but_sick_leave_is_plotted_on_the_day() -> None:
    leave = await at("06:00").list_activity_schedules(27, date(2026, 12, 29))
    assert [a.activity_name for a in leave] == ["Annual Leave"]
    assert await at("10:39").list_activity_schedules(30, DAY) == []
    got = await at("10:40").list_activity_schedules(30, DAY)
    assert [a.activity_name for a in got] == ["Sick Leave"]
    assert await at("10:40").list_activity_schedules(30, date(2026, 12, 29)) == []


async def test_a_form_is_found_by_job_and_visit_date() -> None:
    forms = FixtureForms(FIXTURES, DAY)
    form = await forms.get_test_form(20417, DAY)
    assert form and form.technician_name == "Daniel Reyes" and len(form.items) == 2
    assert await forms.get_test_form(20417, DAY + timedelta(days=1)) is None
    assert await forms.get_test_form(20420, DAY) is None


async def test_forms_move_with_the_anchor() -> None:
    anchor = date(2027, 3, 1)
    assert await FixtureForms(FIXTURES, anchor).get_test_form(20417, anchor) is not None


@pytest.fixture
def clean_factory(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("REDMEN_OPS_CLOCK_FILE", str(tmp_path / "offset.txt"))
    monkeypatch.setenv("REDMEN_OPS_LEDGER_PATH", str(tmp_path / "data" / "ledger.sqlite3"))
    reset_settings()
    factory.reset_gateways()
    yield
    factory.reset_gateways()
    reset_settings()


@pytest.mark.usefixtures("clean_factory")
def test_the_made_up_day_is_kept_across_restarts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(factory, "today_in_sydney", lambda: date(2026, 12, 28))
    first = factory.get_clock().now()
    assert first == datetime(2026, 12, 28, 7, 0, tzinfo=SYDNEY)
    anchor_file = tmp_path / "data" / "fixture-anchor.txt"
    assert anchor_file.read_text(encoding="utf-8").strip() == "2026-12-28"
    factory.reset_gateways()  # the service restarts the next day
    monkeypatch.setattr(factory, "today_in_sydney", lambda: date(2026, 12, 29))
    assert factory.get_clock().now() == first
    assert anchor_file.read_text(encoding="utf-8").strip() == "2026-12-28"


@pytest.mark.usefixtures("clean_factory")
async def test_a_restart_on_a_later_day_moves_no_visit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ledger = Ledger(tmp_path / "data" / "ledger.sqlite3")

    def deps() -> Deps:
        return Deps(
            factory.get_simpro(),
            factory.get_forms(),
            ledger,
            factory.get_clock(),
            load_rules(),
            factory.get_whiteboard(),
            factory.get_report_list(),
        )

    monkeypatch.setattr(factory, "today_in_sydney", lambda: date(2026, 12, 28))
    first = await detect_events(deps())
    assert not [e for e in first if e.kind is EventKind.MOVED]
    factory.reset_gateways()
    clear_event_cache()
    monkeypatch.setattr(factory, "today_in_sydney", lambda: date(2026, 12, 29))
    later = await detect_events(deps())
    assert not [e for e in later if e.kind is EventKind.MOVED]
    assert {e.schedule_id for e in later if e.kind is EventKind.ASSIGNED} == {
        e.schedule_id for e in first if e.kind is EventKind.ASSIGNED
    }


def test_the_anchor_is_written_once_and_read_after(tmp_path: Path) -> None:
    assert factory.read_anchor(tmp_path) is None
    assert factory.fixture_anchor(tmp_path, date(2027, 2, 1)) == date(2027, 2, 1)
    assert factory.fixture_anchor(tmp_path, date(2027, 2, 5)) == date(2027, 2, 1)
    assert factory.read_anchor(tmp_path) == date(2027, 2, 1)


@pytest.mark.usefixtures("clean_factory")
def test_factory_gives_the_fixture_readers_in_phase_1() -> None:
    simpro = factory.get_simpro()
    assert isinstance(simpro, FixtureSimpro) and factory.get_simpro() is simpro
    assert isinstance(factory.get_forms(), FixtureForms)
    clock = factory.get_clock()
    assert clock is factory.get_clock() and isinstance(clock, OffsetClock)
    now = clock.now()
    assert (now.hour, now.minute) == (7, 0)
    assert now.date() == datetime.now(UTC).astimezone(SYDNEY).date()
    factory.reset_gateways()
    assert factory.get_simpro() is not simpro


async def test_fixture_whiteboard_reads_every_technician() -> None:
    from redmen_ops.gateways.fixture_whiteboard import FixtureWhiteboard

    rows = await FixtureWhiteboard(FIXTURES, anchor=DAY).list_qualifications()
    assert rows is not None
    assert sorted(r.staff_id for r in rows) == list(range(27, 34))
    for row in rows:
        assert row.skills and all(isinstance(v, bool) for v in row.skills.values())
    by_id = {r.staff_id: r for r in rows}
    assert by_id[27].skills["Monthly testing: pumps / sprinklers"] is True
    assert by_id[29].skills["Monthly testing: pumps / sprinklers"] is False
    (licence,) = by_id[31].licences
    assert licence.name == "Confined space ticket" and licence.expires == DAY + timedelta(days=3)


async def test_the_whiteboard_dates_move_with_the_anchor() -> None:
    from redmen_ops.gateways.fixture_whiteboard import FixtureWhiteboard

    later = DAY + timedelta(days=10)
    rows = await FixtureWhiteboard(FIXTURES, anchor=later).list_qualifications()
    assert rows is not None
    (licence,) = next(r for r in rows if r.staff_id == 31).licences
    assert licence.expires == later + timedelta(days=3)
