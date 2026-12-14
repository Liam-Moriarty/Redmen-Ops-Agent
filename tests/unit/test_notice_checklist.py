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
    assert "The draft names a day other than today." in check_notice(other, facts)
    iso = _with(text, "We will return on 2027-01-12.")
    assert "The draft names a day other than today." in check_notice(iso, facts)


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


async def test_the_to_line_and_the_subject_line_must_be_untouched() -> None:
    text, facts = await _notice()
    assert text.startswith("To: [")
    lines = text.split("\n")
    lines[0] = "To: tom@x.example"
    problems = check_notice("\n".join(lines), facts)
    assert "The To line was changed." in problems
    lines = text.split("\n")
    lines[1] = "Topic: hello"
    assert "The subject line is missing." in check_notice("\n".join(lines), facts)


FULL_WIDTH_DRAFT = "".join(chr(ord(c) + 0xFEE0) for c in "DRAFT") + " - NOT SENT"


@pytest.mark.parametrize(
    "line", ["DRAFT - NOT SENT - STAFF SEND THIS BY HAND", "draft - not sent", FULL_WIDTH_DRAFT]
)
async def test_the_old_draft_not_sent_line_fails_wherever_it_sits(line: str) -> None:
    text, facts = await _notice()
    assert "The draft still holds the 'draft, not sent' line." in check_notice(f"{line}\n{text}", facts)
    assert "The draft still holds the 'draft, not sent' line." in check_notice(_with(text, line), facts)


async def test_an_empty_text_does_not_crash_the_notice_checklist() -> None:
    _, facts = await _notice()
    assert "The To line was changed." in check_notice("", facts)


async def test_the_sign_off_must_be_intact() -> None:
    text, facts = await _notice()
    assert check_notice(text + "\nP.S.", facts)
    assert check_notice(text.replace("[Your name]", "Sam"), facts)


def test_contact_detection_predicates() -> None:
    assert contains_email("write to tom@x.example now")
    assert not contains_email("Monday 28 December 2026")
    assert contains_phone("call 0400 555 027")
    assert not contains_phone("Monday 28 December 2026 at the site")


def _problems(text: str, facts: dict[str, str], extra: str) -> list[str]:
    return check_notice(_with(text, extra), facts)


@pytest.mark.parametrize(
    "bad",
    [
        "at 9:00",
        "at 9.30",
        "at 09:15",
        "around 9am",
        "around 3 PM",
        "9 a.m.",
        "3 p.m.",
        "9am.",
        "at 0900 hrs",
        "1500 hours",
        "1500h",
        "9 o'clock",
        "9 oclock",
        "at noon",
        "around midday",
    ],
)
async def test_every_clock_form_is_caught(bad: str) -> None:
    text, facts = await _notice()
    assert "The draft gives a clock time." in _problems(text, facts, bad)


async def test_a_year_or_plain_number_is_not_a_clock_time() -> None:
    text, facts = await _notice()
    assert check_notice(_with(text, "Job 2026 covers 1500 metres."), facts) == []


@pytest.mark.parametrize(
    "bad, problem",
    [
        ("ht​tps://x.example", "The draft holds a link."),
        ("guar​antee", "The draft makes a promise."),
        ("at 9​:00", "The draft gives a clock time."),
        ("js​on", "The draft holds system wording."),
        ("ｗｗｗ.x.example", "The draft holds a link."),  # noqa: RUF001 (full-width on purpose)
    ],
)
async def test_hidden_and_wide_characters_do_not_defeat_the_rules(bad: str, problem: str) -> None:
    text, facts = await _notice()
    assert problem in _problems(text, facts, bad)


@pytest.mark.parametrize(
    "bad",
    [
        "guarantee",
        "guaranteed",
        "guarantees",
        "guaranteeing",
        "promise",
        "promised",
        "promises",
        "promising",
        "we will definitely",
        "without fail",
        "certainly will",
    ],
)
async def test_every_promise_form_is_caught(bad: str) -> None:
    text, facts = await _notice()
    assert "The draft makes a promise." in _problems(text, facts, f"We {bad} it")


@pytest.mark.parametrize("bad", ["Done?", "please confirm", "let us know", "can you", "could you"])
async def test_every_question_form_is_caught(bad: str) -> None:
    text, facts = await _notice()
    assert "The draft asks the client a question." in _problems(text, facts, bad)


@pytest.mark.parametrize(
    "bad",
    ["as an AI", "language model", "JSON", "prompt", "tool call", "schedule ID", "draft ID", "placeholder"],
)
async def test_every_system_word_is_caught(bad: str) -> None:
    text, facts = await _notice()
    assert "The draft holds system wording." in _problems(text, facts, f"See the {bad} here")


@pytest.mark.parametrize("bad", ["http://x.example", "https://x.example", "www.x.example"])
async def test_every_link_form_is_caught(bad: str) -> None:
    text, facts = await _notice()
    assert "The draft holds a link." in _problems(text, facts, bad)


@pytest.mark.parametrize("bad", ["$120", "120 dollars", "$  120", "AUD 120", "120 AUD", "120 bucks"])
async def test_every_price_form_is_caught(bad: str) -> None:
    text, facts = await _notice()
    assert "The draft mentions a price." in _problems(text, facts, bad)


async def test_the_length_boundary() -> None:
    text, facts = await _notice()
    pad = "x" * (1800 - len(text) - 1)  # one newline is added by _with
    exactly = _with(text, pad)
    assert len(exactly) == 1800 and check_notice(exactly, facts) == []
    assert "The draft is too long." in check_notice(_with(text, pad + "x"), facts)


async def _moved() -> tuple[str, dict[str, str]]:
    from datetime import date

    visit = await visit_at(48213)
    days = {"new_day": date(2027, 1, 12), "old_day": date(2026, 12, 28)}
    return first_draft(DraftKind.VISIT_MOVED, visit, RULES, **days), notice_facts(
        DraftKind.VISIT_MOVED, visit, **days
    )


async def test_a_moved_notice_without_the_new_day_fails() -> None:
    text, facts = await _moved()
    assert "The new day is missing." in check_notice(text.replace("Tuesday 12 January 2027", "soon"), facts)


async def test_a_moved_notice_without_the_old_day_fails() -> None:
    text, facts = await _moved()
    assert "The old day is missing." in check_notice(
        text.replace("booked for Monday 28 December 2026", "booked"), facts
    )


@pytest.mark.parametrize("kind", [DraftKind.ON_THE_WAY, DraftKind.NO_LONGER_ON_THE_WAY])
async def test_a_same_day_notice_with_another_day_fails(kind: DraftKind) -> None:
    visit = await visit_at(48213)
    facts = notice_facts(kind, visit)
    text = first_draft(kind, visit, RULES)
    problems = _problems(text, facts, "See you on Tuesday 12 January 2027.")
    assert "The draft names a day other than today." in problems


@pytest.mark.parametrize(
    "key, sentence",
    [
        ("technician_name", "The technician's name is not known."),
        ("contact_name", "The contact's name is not known."),
        ("site_name", "The site name is not known."),
        ("visit_day", "The visit day is not known."),
    ],
)
async def test_an_empty_fact_is_a_problem(key: str, sentence: str) -> None:
    text, facts = await _notice()
    assert sentence in check_notice(text, {**facts, key: ""})


@pytest.mark.parametrize(
    "key, sentence", [("old_day", "The old day is not known."), ("new_day", "The new day is not known.")]
)
async def test_an_empty_moved_day_is_a_problem(key: str, sentence: str) -> None:
    text, facts = await _moved()
    assert sentence in check_notice(text, {**facts, key: ""})


async def test_the_declined_email_must_hold_the_job_number() -> None:
    visit = await visit_at(48213)
    text = first_draft(DraftKind.DECLINED, visit, RULES, reason="Not needed.")
    facts = notice_facts(DraftKind.DECLINED, visit, reason="Not needed.")
    assert not check_notice(text, facts)
    assert "The job number is missing." in check_notice(text.replace(str(visit.job.id), "x"), facts)


async def test_the_declined_to_line_must_be_untouched() -> None:
    visit = await visit_at(48213)
    text = first_draft(DraftKind.DECLINED, visit, RULES)
    changed = text.replace("The KAM and the CEA (staff add the addresses)", "Someone else")
    assert "The To line was changed." in check_notice(changed, notice_facts(DraftKind.DECLINED, visit))


@pytest.mark.parametrize("extra", ["We will be there at 9:00.", "We guarantee a visit.", "It costs $50."])
async def test_the_why_email_keeps_the_clock_promise_and_price_rules(extra: str) -> None:
    visit = await visit_at(48213)
    text = _with(first_draft(DraftKind.ASK_WHY, visit, RULES), extra)
    assert check_notice(text, notice_facts(DraftKind.ASK_WHY, visit))


@pytest.mark.parametrize("reason", ["Why do you need this?", "we close at 5pm", "it costs too much, $50"])
async def test_the_declined_email_may_quote_any_reason_as_given(reason: str) -> None:
    visit = await visit_at(48213)
    text = first_draft(DraftKind.DECLINED, visit, RULES, reason=reason)
    assert reason in text
    assert not check_notice(text, notice_facts(DraftKind.DECLINED, visit, reason=reason))


@pytest.mark.parametrize("extra", ["We start at 9:00.", "It costs $50.", "We guarantee it."])
async def test_the_declined_email_still_checks_the_text_outside_the_quote(extra: str) -> None:
    visit = await visit_at(48213)
    text = _with(first_draft(DraftKind.DECLINED, visit, RULES, reason="Not needed."), extra)
    assert check_notice(text, notice_facts(DraftKind.DECLINED, visit, reason="Not needed."))


async def test_content_after_the_quoted_reason_on_its_line_fails() -> None:
    visit = await visit_at(48213)
    facts = notice_facts(DraftKind.DECLINED, visit, reason="Not needed.")
    text = first_draft(DraftKind.DECLINED, visit, RULES, reason="Not needed.")
    forged = text.replace('"Not needed."', '"Not needed." We guarantee a visit at 9:00. http://evil')
    problems = check_notice(forged, facts)
    assert "The line quoting the client's reason was changed." in problems
    assert "The draft gives a clock time." in problems
    assert "The draft holds a link." in problems


async def test_a_second_reason_line_fails() -> None:
    visit = await visit_at(48213)
    facts = notice_facts(DraftKind.DECLINED, visit, reason="Not needed.")
    text = first_draft(DraftKind.DECLINED, visit, RULES, reason="Not needed.")
    forged = _with(text, 'Reason given by the client: "It costs $50 at 9:00"')
    problems = check_notice(forged, facts)
    assert "The line quoting the client's reason was changed." in problems
    assert "The draft mentions a price." in problems


async def test_a_missing_reason_line_fails_and_no_reason_given_passes() -> None:
    visit = await visit_at(48213)
    facts = notice_facts(DraftKind.DECLINED, visit)
    text = first_draft(DraftKind.DECLINED, visit, RULES)
    assert not check_notice(text, facts)
    gone = "\n".join(line for line in text.split("\n") if not line.startswith("Reason given"))
    assert "The line quoting the client's reason was changed." in check_notice(gone, facts)
