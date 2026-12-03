import pytest
from helpers import visit_at

from redmen_ops.domain.job_ref import DraftKind
from redmen_ops.drafting.notice_checklist import check_notice
from redmen_ops.drafting.notice_templates import first_draft, notice_facts
from redmen_ops.guardrails.redact import contains_email, contains_phone
from redmen_ops.rules import load_rules

RULES = load_rules()


async def _notice() -> tuple[str, dict[str, str]]:
    visit = await visit_at(48213)
    return first_draft(DraftKind.VISIT_NOTICE, visit, RULES), notice_facts(DraftKind.VISIT_NOTICE, visit)


def _with(text: str, extra: str) -> str:
    """The extra words slipped into the body, before the sign-off."""
    return text.replace("\n\nRegards,", f"\n{extra}\n\nRegards,")


@pytest.mark.parametrize(
    "bad, problem",
    [
        ("at 9:00", "gives a clock time"),
        ("around 9am", "gives a clock time"),
        ("around 10.30", "gives a clock time"),
        ("0400 555 027", "holds a phone number"),
        ("tom@x.example", "holds an email address"),
        ("$120", "mentions a price"),
        ("120 dollars", "mentions a price"),
        ("we guarantee", "makes a promise"),
        ("without fail", "makes a promise"),
        ("https://x.example", "holds a link"),
        ("www.x.example", "holds a link"),
        ("Please confirm?", "asks the client a question"),
        ("let us know", "asks the client a question"),
        ("as an AI", "holds system wording"),
        ("a tool call", "holds system wording"),
    ],
)
async def test_the_checklist_names_the_problem(bad: str, problem: str) -> None:
    text, facts = await _notice()
    problems = check_notice(_with(text, bad), facts)
    assert any(problem in p for p in problems), problems


async def test_a_date_is_not_a_clock_time_or_a_phone_number() -> None:
    text, facts = await _notice()
    assert check_notice(text, facts) == []


async def test_the_checklist_needs_the_technician_and_the_day() -> None:
    text, facts = await _notice()
    assert check_notice(text.replace("Daniel Reyes", "someone"), facts)
    assert check_notice(text.replace("Monday 28 December 2026", "next week"), facts)


async def test_the_on_the_way_email_may_not_name_a_day_other_than_today() -> None:
    visit = await visit_at(48213)
    facts = notice_facts(DraftKind.ON_THE_WAY, visit)
    text = first_draft(DraftKind.ON_THE_WAY, visit, RULES)
    assert check_notice(text, facts) == []
    other = _with(text, "We will return on Tuesday 12 January 2027.")
    assert any("day" in p for p in check_notice(other, facts))
    iso = _with(text, "We will return on 2027-01-12.")
    assert any("day" in p for p in check_notice(iso, facts))


async def test_a_moved_notice_needs_both_days() -> None:
    from datetime import date

    visit = await visit_at(48213)
    days = {"new_day": date(2027, 1, 12), "old_day": date(2026, 12, 28)}
    facts = notice_facts(DraftKind.VISIT_MOVED, visit, **days)
    text = first_draft(DraftKind.VISIT_MOVED, visit, RULES, **days)
    assert check_notice(text, facts) == []
    assert check_notice(text.replace("booked for Monday 28 December 2026", "booked for a day"), facts)


async def test_a_draft_over_1800_characters_fails() -> None:
    text, facts = await _notice()
    assert "The draft is too long." in check_notice(_with(text, "x" * 1800), facts)


async def test_the_header_and_the_to_line_must_be_untouched() -> None:
    text, facts = await _notice()
    assert "The header line was changed." in check_notice(text.replace("DRAFT - NOT SENT", "DRAFT"), facts)
    lines = text.split("\n")
    lines[1] = "To: tom@x.example"
    problems = check_notice("\n".join(lines), facts)
    assert "The To line was changed." in problems
    lines = text.split("\n")
    lines[2] = "Topic: hello"
    assert "The subject line is missing." in check_notice("\n".join(lines), facts)


async def test_the_sign_off_must_be_intact() -> None:
    text, facts = await _notice()
    assert check_notice(text + "\nP.S.", facts)
    assert check_notice(text.replace("[Your name]", "Sam"), facts)


def test_contact_detection_predicates() -> None:
    assert contains_email("write to tom@x.example now")
    assert not contains_email("Monday 28 December 2026")
    assert contains_phone("call 0400 555 027")
    assert not contains_phone("Monday 28 December 2026 at the site")
