import base64
import json
from collections.abc import Iterator
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from helpers import ask_for_service_reports, deps_at, run_crew

from redmen_ops.captain import tools
from redmen_ops.crews import client_notice, field_notes, service_report, visit_watch
from redmen_ops.deps import set_deps
from redmen_ops.gateways import fixture_simpro
from redmen_ops.watch.assemble import assemble_visit


@pytest.fixture(autouse=True)
def _report_writer() -> Iterator[None]:
    async def writer(agent: Any, text: str, **_: Any) -> str:
        return json.dumps({"work_completed": "Tested the loop.", "still_to_do": "Nothing further."})

    service_report.set_runner(writer)
    yield
    service_report.set_runner(None)


async def test_a_visit_has_no_contact_details() -> None:
    visit = await assemble_visit(48213, deps_at("10:30"))
    assert visit is not None
    text = repr(visit)
    assert "@" not in text and "0400" not in text and "5550" not in text
    assert visit.contact_name == "Tom Whelan"
    assert visit.contact_given_name == "Tom"
    assert visit.has_contact_email is True
    assert visit.technician_name == "Daniel Reyes" and visit.is_contractor is False
    assert visit.job_kind == "fire_detection_test"
    assert visit.visit_day.isoformat() == "2026-12-28"


async def test_the_technician_name_is_cleaned_like_every_other_name() -> None:
    deps = deps_at("10:30")
    real = deps.simpro.get_schedule

    async def dirty(schedule_id: int) -> Any:
        schedule = await real(schedule_id)
        assert schedule is not None
        name = "Daniel <b>Reyes</b> daniel@redmen.example 0400 555 027"
        return schedule.model_copy(update={"staff": schedule.staff.model_copy(update={"name": name})})

    deps.simpro.get_schedule = dirty  # type: ignore[method-assign]
    visit = await assemble_visit(48213, deps)
    assert visit is not None
    assert visit.technician_name.startswith("Daniel Reyes")
    assert "<b>" not in visit.technician_name and "@" not in visit.technician_name
    assert "0400" not in visit.technician_name


async def test_a_visit_knows_a_missing_email() -> None:
    visit = await assemble_visit(48221, deps_at("10:30"))
    assert visit is not None
    assert visit.has_contact_email is False
    assert visit.contact_name == "Anton Brandt"


async def test_off_sick_is_read_from_activity_schedules() -> None:
    sick = await assemble_visit(48216, deps_at("12:00"))
    assert sick is not None and sick.off_sick is True
    before = await assemble_visit(48216, deps_at("10:30"))  # her sick leave is plotted at 10:40
    assert before is not None and before.off_sick is False


async def test_a_schedule_that_is_gone_gives_none() -> None:
    assert await assemble_visit(99999, deps_at("10:30")) is None


async def test_a_contractor_is_marked() -> None:
    visit = await assemble_visit(48219, deps_at("10:30"))
    assert visit is not None and visit.is_contractor is True


async def test_the_work_note_signatures_photos_and_form_come_through() -> None:
    visit = await assemble_visit(48213, deps_at("10:30"))
    assert visit is not None
    assert visit.work_note.startswith("Monthly test completed.")
    assert "<p>" not in visit.work_note and visit.work_order is not None
    assert visit.work_order.description_notes == visit.work_note
    assert visit.work_note_customer_visible is True
    assert visit.photo_names == ("panel-before.jpg", "panel-after.jpg", "test-sheet-20417.jpg")
    assert visit.technician_signed and visit.customer_signed
    assert visit.form is not None and len(visit.form.items) == 2
    assert [s.status_name for s in visit.statuses] == ["Travelling", "Onsite", "Completed"]


async def test_a_note_not_meant_for_the_customer_is_flagged() -> None:
    visit = await assemble_visit(48221, deps_at("14:30"))
    assert visit is not None and visit.work_note_customer_visible is False


async def test_a_visit_with_no_work_order_has_empty_field_notes() -> None:
    visit = await assemble_visit(48217, deps_at("10:30"))
    assert visit is not None
    assert visit.work_order is None and visit.work_note == "" and visit.photo_names == ()
    assert not visit.technician_signed and not visit.customer_signed and visit.statuses == ()


async def test_free_text_is_plain_and_scripts_are_gone() -> None:
    visit = await assemble_visit(48220, deps_at("14:00"))
    assert visit is not None
    assert "<script" not in visit.work_note and "x</script>" not in visit.work_note
    assert "audit@outside.example" not in visit.work_note and "[email removed]" in visit.work_note
    assert "<p>" not in visit.access_notes and visit.access_notes.startswith("Report to the school office.")


MARKER = "PRIVATEMARKER7Q4Z"


async def test_private_notes_reach_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    """A unique marker in every site's private notes is nowhere: not in the reader's memory, the visit, any
    card any crew posts for the visit, or any tool result the Captain gets."""
    real = fixture_simpro.load_fixture_set

    def planted(directory: Path, anchor: date) -> dict[str, list[dict[str, Any]]]:
        data = real(directory, anchor)
        for site in data["sites"]:
            site["PrivateNotes"] = f"<p>{MARKER} alarm code 4321</p>"
        return data

    monkeypatch.setattr(fixture_simpro, "load_fixture_set", planted)
    deps = ask_for_service_reports(deps_at("16:00"))
    assert MARKER not in repr(vars(deps.simpro))
    visit = await assemble_visit(48213, deps)
    assert visit is not None and MARKER not in repr(visit)

    cards: list[dict[str, Any]] = []
    for crew, job, key in (
        (visit_watch.run, "48213:completed", "visit_watch"),
        (field_notes.run, "48213:field_notes", "field_notes"),
        (client_notice.run, "48217:visit_notice", "client_notice"),
        (service_report.run, "48213:completed", "service_report"),
    ):
        _, made = await run_crew(crew, job, deps, key)
        cards.extend(made)
    expected = {"visit-48213", "notes-48213", "visit_notice-48217", "service_report-48213"}
    assert {c["id"] for c in cards} >= expected
    text = json.dumps(cards) + "".join(base64.b64decode(f["b64"]).decode() for c in cards for f in c["files"])
    assert MARKER not in text

    set_deps(deps)
    try:
        results = [
            await tools.get_visit(48213),
            await tools.list_visits("today"),
            await tools.technician_day("Daniel", "today"),
            await tools.list_waiting_drafts(),
        ]
    finally:
        set_deps(None)
    assert MARKER not in json.dumps(results)
