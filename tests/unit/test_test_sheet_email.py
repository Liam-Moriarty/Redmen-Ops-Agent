"""The fixed email a signed test sheet goes out with, and what may never be written in it."""

from dataclasses import replace

import pytest
from helpers import visit_at

from redmen_ops.drafting.test_sheet_email import (
    RESULT_PROBLEM,
    build_test_sheet_email,
    check_test_sheet_email,
)


async def test_the_email_is_written_line_for_line() -> None:
    visit = await visit_at(48213)
    text = build_test_sheet_email(visit, {"monthly"})
    site, day = visit.site_name, "Monday 28 December 2026"
    assert text == (
        f"To: [{visit.contact_name}, {site}]\n"
        f"Subject: Test sheet for {day} - {site}\n"
        "\n"
        f"Hello {visit.contact_given_name},\n"
        "\n"
        f"The test sheet from our monthly test at {site} on {day} is attached.\n"
        "Daniel Reyes carried out the test and filled in the sheet.\n"
        "\n"
        "If you have a question about it, you can reply to this email.\n"
        "\n"
        "Regards,\n[Your name]\nRedmen Fire Protection"
    )
    assert check_test_sheet_email(text, visit) == []


async def test_how_often_is_named_only_when_the_job_says_one_thing() -> None:
    visit = await visit_at(48213)
    assert "our test at" in build_test_sheet_email(visit)
    assert "our test at" in build_test_sheet_email(visit, {"monthly", "annual"})
    assert "our 6-month test at" in build_test_sheet_email(visit, {"6-month"})


async def test_a_visit_with_no_contact_name_still_gets_a_greeting() -> None:
    visit = replace(await visit_at(48213), contact_given_name="")
    assert "\nHello there,\n" in build_test_sheet_email(visit)


@pytest.mark.parametrize(
    "line",
    [
        "Everything passed.",
        "One detector failed.",
        "The system is compliant.",
        "No faults were found.",
        "The sheet is signed.",
    ],
)
async def test_the_email_may_never_say_how_the_test_went(line: str) -> None:
    visit = await visit_at(48213)
    text = build_test_sheet_email(visit, {"monthly"}).replace("If you have", f"{line}\nIf you have")
    assert check_test_sheet_email(text, visit) == [RESULT_PROBLEM]


async def test_a_site_whose_name_holds_such_a_word_is_fine() -> None:
    visit = replace(await visit_at(48213), site_name="Mitchell Pass Lodge")
    assert check_test_sheet_email(build_test_sheet_email(visit), visit) == []


async def test_the_rules_of_every_client_email_hold_too() -> None:
    visit = await visit_at(48213)
    text = build_test_sheet_email(visit, {"monthly"})
    assert check_test_sheet_email(text.replace("Daniel Reyes", "Someone"), visit)
    assert check_test_sheet_email(text.replace("If you", "Call 0400 555 027. If you"), visit)
    assert check_test_sheet_email(text.replace("Regards", "Cheers"), visit)
