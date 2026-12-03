from helpers import deps_at

from redmen_ops.watch.assemble import assemble_visit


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
    assert visit.photo_names == ("panel-before.jpg", "panel-after.jpg")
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


async def test_private_notes_are_never_read() -> None:
    deps = deps_at("10:30")
    visit = await assemble_visit(48213, deps)
    site = await deps.simpro.get_site(3391)
    assert visit is not None and site is not None
    assert site.private_notes == "" or site.private_notes not in visit.access_notes
    assert "private" not in repr(visit.job.site).lower()
