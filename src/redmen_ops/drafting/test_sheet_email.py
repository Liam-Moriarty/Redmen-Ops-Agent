"""The email a signed test sheet goes out with. Fixed text, no model: there is no Redmen template, so it is an
ordinary short email. It never says how a test went or that the sheet is signed: staff check that."""

from __future__ import annotations

import re
from collections.abc import Collection

from redmen_ops.domain.job_ref import DraftKind
from redmen_ops.domain.visit import Visit
from redmen_ops.drafting.common_rules import SIGN_OFF
from redmen_ops.drafting.notice_checklist import check_notice
from redmen_ops.drafting.notice_templates import format_day, notice_facts
from redmen_ops.guardrails.redact import plain_text

__test__ = False  # the name starts with "test": pytest must not collect it

RESULT_PROBLEM = "The email says how a test went. The test sheet says it, not the email."
_RESULT = re.compile(
    r"\b(?:pass(?:es|ed)?|fail(?:s|ed|ure)?|complian(?:t|ce)|complies|comply|no (?:faults?|defects?|issues?)"
    r"|working (?:well|correctly)|in order|signed)\b",
    re.IGNORECASE,
)


def build_test_sheet_email(visit: Visit, frequencies: Collection[str] = ()) -> str:
    """The whole email: To, Subject, text and sign-off. `frequencies` is how often the test is done; it is
    named only when there is exactly one."""
    day = format_day(visit.visit_day)
    often = f"{next(iter(frequencies))} " if len(frequencies) == 1 else ""
    return "\n".join(
        [
            f"To: [{visit.contact_name}, {visit.site_name}]",
            f"Subject: Test sheet for {day} - {visit.site_name}",
            "",
            f"Hello {visit.contact_given_name or 'there'},",
            "",
            f"The test sheet from our {often}test at {visit.site_name} on {day} is attached.",
            f"{visit.technician_name} carried out the test and filled in the sheet.",
            "",
            "If you have a question about it, you can reply to this email.",
            "",
            SIGN_OFF,
        ]
    )


def test_sheet_facts(visit: Visit) -> dict[str, str]:
    return notice_facts(DraftKind.TEST_SHEET, visit)


test_sheet_facts.__test__ = False  # type: ignore[attr-defined]


def check_test_sheet_email(text: str, visit: Visit) -> list[str]:
    """The rules of every client email, and nothing about how the test went. The names of the site, the
    contact and the technician are taken out first: "Pass Street" is not a result."""
    problems = check_notice(text, test_sheet_facts(visit))
    words = plain_text(text)
    for name in (visit.site_name, visit.contact_name, visit.technician_name):
        words = words.replace(name, " ")
    if _RESULT.search(words):
        problems.append(RESULT_PROBLEM)
    return problems
