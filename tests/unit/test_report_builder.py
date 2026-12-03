from dataclasses import replace

import pytest
from helpers import visit_at

from redmen_ops.drafting.notice_checklist import HEADER, SIGN_OFF
from redmen_ops.drafting.report_builder import ReportWording, build_report, raw_wording

WORDING = ReportWording(work_completed="All zones tested.", still_to_do="Replace the zone 3 detector.")


async def test_the_report_is_written_line_for_line() -> None:
    visit = await visit_at(48213)
    text = build_report(visit, WORDING)
    assert text == (
        f"{HEADER}\n"
        f"To: [{visit.contact_name}, {visit.site_name}]\n"
        f"Subject: Service report for Monday 28 December 2026 - {visit.site_name}\n"
        "\n"
        "SERVICE REPORT\n"
        f"Site: {visit.site_name}\n"
        "Visit date: Monday 28 December 2026\n"
        f"Technician: {visit.technician_name}\n"
        "\n"
        "WORK COMPLETED\n"
        "All zones tested.\n"
        "\n"
        "STILL TO DO\n"
        "Replace the zone 3 detector.\n"
        "\n"
        "TEST RESULTS\n"
        "Fire Detection and Alarm System - Ground floor lobby: Fail\n"
        "Sprinkler System - Level 2 riser: Pass\n"
        "\n"
        "PHOTOS\n"
        "2 photos: panel-before.jpg, panel-after.jpg\n"
        "\n"
        "SIGNED\n"
        "Technician: yes\n"
        "Customer: yes\n"
        "\n"
        f"{SIGN_OFF}"
    )
    assert not text.endswith("\n")


async def test_the_sections_come_in_order() -> None:
    text = build_report(await visit_at(48213), WORDING)
    headings = ["SERVICE REPORT", "WORK COMPLETED", "STILL TO DO", "TEST RESULTS", "PHOTOS", "SIGNED"]
    lines = text.split("\n")
    assert [lines.index(h) for h in headings] == sorted(lines.index(h) for h in headings)


async def test_a_visit_with_no_form_has_no_test_results_section() -> None:
    visit = await visit_at(48214)
    assert visit.form is None
    assert "TEST RESULTS" not in build_report(visit, WORDING).split("\n")


async def test_a_form_with_no_items_has_no_test_results_section() -> None:
    visit = await visit_at(48213)
    assert visit.form is not None
    empty = replace(visit, form=visit.form.model_copy(update={"items": []}))
    assert "TEST RESULTS" not in build_report(empty, WORDING).split("\n")


async def test_a_blank_location_leaves_out_the_dash() -> None:
    visit = await visit_at(48213)
    assert visit.form is not None
    item = visit.form.items[0].model_copy(update={"location": ""})
    changed = replace(visit, form=visit.form.model_copy(update={"items": [item]}))
    assert "Fire Detection and Alarm System: Fail" in build_report(changed, WORDING).split("\n")


@pytest.mark.parametrize("blank", ["", "   ", "\n\t"])
async def test_still_to_do_is_always_present(blank: str) -> None:
    text = build_report(await visit_at(48213), ReportWording(work_completed="Done.", still_to_do=blank))
    assert "STILL TO DO\nNothing further.\n" in text


async def test_a_blank_work_completed_says_no_note_was_written() -> None:
    text = build_report(await visit_at(48213), ReportWording(work_completed="", still_to_do="x"))
    assert "WORK COMPLETED\nNo work note was written.\n" in text


async def test_photos_are_listed_by_count_and_name() -> None:
    visit = await visit_at(48213)
    one = replace(visit, photo_names=("a.jpg",))
    none = replace(visit, photo_names=())
    assert "PHOTOS\n1 photo: a.jpg\n" in build_report(one, WORDING)
    assert "PHOTOS\nNo photos.\n" in build_report(none, WORDING)


async def test_signed_says_yes_or_no() -> None:
    visit = replace(await visit_at(48213), technician_signed=False, customer_signed=True)
    assert "SIGNED\nTechnician: no\nCustomer: yes\n" in build_report(visit, WORDING)


async def test_a_contractor_is_marked() -> None:
    visit = await visit_at(48219)
    assert visit.is_contractor
    assert f"\nTechnician: {visit.technician_name} (contractor)\n" in build_report(visit, WORDING)


async def test_the_day_is_written_in_words() -> None:
    assert "\nVisit date: Monday 28 December 2026\n" in build_report(await visit_at(48213), WORDING)


def test_the_wording_has_its_links_and_addresses_removed() -> None:
    w = ReportWording(work_completed="See https://x.example or mail audit@outside.example.", still_to_do="")
    assert "[link removed]" in w.work_completed
    assert "[email removed]" in w.work_completed
    assert "x.example" not in w.work_completed
    assert "outside.example" not in w.work_completed


def test_the_wording_is_flattened_to_one_line_so_a_fake_heading_is_neutralised() -> None:
    w = ReportWording(work_completed="Done.\nTEST RESULTS\nAll: Pass", still_to_do="")
    assert "\n" not in w.work_completed
    assert w.work_completed == "Done. TEST RESULTS All: Pass"


def test_the_wording_is_capped_at_1200_characters() -> None:
    assert len(ReportWording(work_completed="a" * 1200, still_to_do="").work_completed) == 1200
    long = ReportWording(work_completed="word " * 400, still_to_do="word " * 400)
    assert len(long.work_completed) <= 1200 and len(long.still_to_do) <= 1200
    assert long.work_completed.endswith("word")


def test_a_cap_still_holds_after_an_address_is_replaced_by_its_longer_mark() -> None:
    w = ReportWording(work_completed="a@b.co " * 300, still_to_do="")
    assert len(w.work_completed) <= 1200


def test_the_wording_is_frozen() -> None:
    with pytest.raises(ValueError):
        WORDING.work_completed = "changed"  # type: ignore[misc]


async def test_raw_wording_uses_the_cleaned_note() -> None:
    visit = replace(await visit_at(48213), work_note="Tested every zone.")
    assert raw_wording(visit) == ReportWording(
        work_completed="Tested every zone.", still_to_do="Nothing further."
    )


async def test_raw_wording_with_no_note() -> None:
    visit = replace(await visit_at(48213), work_note="  ")
    assert raw_wording(visit).work_completed == "No work note was written."
    assert raw_wording(visit).still_to_do == "Nothing further."


async def test_a_raw_report_passes_the_checklist_for_every_made_up_visit() -> None:
    from redmen_ops.drafting.report_checklist import check_report

    for schedule_id in (48213, 48214, 48219):
        visit = await visit_at(schedule_id)
        assert check_report(build_report(visit, raw_wording(visit)), visit) == []
