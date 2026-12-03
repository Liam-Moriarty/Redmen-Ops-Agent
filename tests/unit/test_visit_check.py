from dataclasses import replace

from helpers import visit_at

from redmen_ops.domain.visit_check import check_completed_visit
from redmen_ops.rules import load_rules

RULES = load_rules()


async def test_the_full_visit_passes() -> None:
    assert check_completed_visit(await visit_at(48213), RULES) == []


async def test_what_is_missing_is_named_in_plain_words() -> None:
    assert check_completed_visit(await visit_at(48216), RULES) == [
        "No work note was written.",
        "The customer did not sign.",
        "The test form has not been filled in.",
        "The technician was marked off sick that day.",
    ]


async def test_no_arrival_is_named() -> None:
    full = await visit_at(48213)
    no_arrival = replace(full, statuses=tuple(s for s in full.statuses if s.status_name != "Onsite"))
    assert check_completed_visit(no_arrival, RULES) == ["No arrival on site was recorded."]


async def test_a_repair_needs_no_test_form() -> None:
    repair = await visit_at(48214)
    assert repair.job_kind == "repair"
    assert check_completed_visit(repair, RULES) == []


async def test_a_work_note_of_only_spaces_counts_as_missing() -> None:
    blank = replace(await visit_at(48213), work_note="  \n\t ")
    assert check_completed_visit(blank, RULES) == ["No work note was written."]


async def test_a_test_form_with_no_items_counts_as_missing() -> None:
    full = await visit_at(48213)
    assert full.form is not None
    empty = replace(full, form=full.form.model_copy(update={"items": []}))
    assert check_completed_visit(empty, RULES) == ["The test form has not been filled in."]


async def test_the_technician_signature_is_named() -> None:
    unsigned = replace(await visit_at(48213), technician_signed=False)
    assert check_completed_visit(unsigned, RULES) == ["The technician did not sign."]


async def test_completed_alone_is_never_enough() -> None:
    full = await visit_at(48213)
    bare = replace(
        full,
        statuses=tuple(s for s in full.statuses if s.status_name == "Completed"),
        work_note="",
        technician_signed=False,
        customer_signed=False,
        form=None,
    )
    problems = check_completed_visit(bare, RULES)
    assert len(problems) >= 3
    assert problems == [
        "No arrival on site was recorded.",
        "No work note was written.",
        "The technician did not sign.",
        "The customer did not sign.",
        "The test form has not been filled in.",
    ]
