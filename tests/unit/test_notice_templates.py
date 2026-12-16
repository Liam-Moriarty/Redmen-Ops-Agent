from datetime import date

import pytest
from helpers import visit_at

from redmen_ops.domain.job_ref import DraftKind
from redmen_ops.drafting.notice_checklist import check_notice
from redmen_ops.drafting.notice_templates import first_draft, format_day, notice_facts
from redmen_ops.rules import load_rules

RULES = load_rules()
NEW_DAY = date(2027, 1, 12)
OLD_DAY = date(2026, 12, 28)

VISIT_NOTICE_48213 = """To: [Tom Whelan, Harbour Street Dental - Level 2, 14 Harbour Street]
Subject: Technician visit on Monday 28 December 2026 - Harbour Street Dental - Level 2, 14 Harbour Street

Hello Tom,

Redmen Fire Protection has booked a technician visit to \
Harbour Street Dental - Level 2, 14 Harbour Street on Monday 28 December 2026.

Your technician will be Daniel Reyes. We cannot give an arrival time yet.

The fire alarm may sound briefly during testing.
Water to the sprinkler system may be isolated for a short time during testing.

A reply to this email confirms the visit.

Regards,
[Your name]
Redmen Fire Protection"""

KINDS = [
    DraftKind.VISIT_NOTICE,
    DraftKind.ON_THE_WAY,
    DraftKind.NO_LONGER_ON_THE_WAY,
    DraftKind.VISIT_MOVED,
]


def _extra(kind: DraftKind) -> dict[str, date]:
    return {"new_day": NEW_DAY, "old_day": OLD_DAY} if kind is DraftKind.VISIT_MOVED else {}


async def _draft(kind: DraftKind, schedule_id: int = 48213) -> tuple[str, dict[str, str]]:
    visit = await visit_at(schedule_id)
    extra = _extra(kind)
    return first_draft(kind, visit, RULES, **extra), notice_facts(kind, visit, **extra)


def test_format_day_has_no_leading_zero() -> None:
    assert format_day(date(2027, 1, 5)) == "Tuesday 5 January 2027"


async def test_the_visit_notice_reads_exactly() -> None:
    assert first_draft(DraftKind.VISIT_NOTICE, await visit_at(48213), RULES) == VISIT_NOTICE_48213


@pytest.mark.parametrize("schedule_id", [48213, 48214, 48217, 48219])
@pytest.mark.parametrize("kind", KINDS)
async def test_each_kind_passes_its_own_checklist(kind: DraftKind, schedule_id: int) -> None:
    text, facts = await _draft(kind, schedule_id)
    assert check_notice(text, facts) == []
    assert text.startswith("To: [")
    assert "draft - not sent" not in text.lower()
    assert text.endswith("Regards,\n[Your name]\nRedmen Fire Protection")


async def test_a_contractor_is_named_as_our_contractor() -> None:
    visit = await visit_at(48219)
    assert visit.is_contractor
    name = visit.technician_name
    assert f"Your technician will be our contractor {name}." in first_draft(
        DraftKind.VISIT_NOTICE, visit, RULES
    )
    assert f"Our contractor, {name}, is on the way" in first_draft(DraftKind.ON_THE_WAY, visit, RULES)
    assert f"our contractor, {name}," in first_draft(DraftKind.NO_LONGER_ON_THE_WAY, visit, RULES)
    moved = first_draft(DraftKind.VISIT_MOVED, visit, RULES, new_day=NEW_DAY, old_day=OLD_DAY)
    assert f"Your technician will be our contractor {name}." in moved


async def test_a_repair_gets_only_the_repair_line() -> None:
    visit = await visit_at(48219)
    text = first_draft(DraftKind.VISIT_NOTICE, visit, RULES)
    assert "The technician will attend to carry out the repair work." in text
    assert "fire alarm" not in text


async def test_on_the_way_and_no_longer_on_the_way_texts() -> None:
    visit = await visit_at(48213)
    site = visit.site_name
    on = first_draft(DraftKind.ON_THE_WAY, visit, RULES)
    assert f"Subject: Your technician is on the way - {site}" in on
    assert f"Your technician, Daniel Reyes, is on the way to {site} now." in on
    off = first_draft(DraftKind.NO_LONGER_ON_THE_WAY, visit, RULES)
    assert f"Subject: Change to today's technician visit - {site}" in off
    assert "The technician is no longer on the way. We will contact you about a new day." in off


async def test_visit_moved_text_and_facts() -> None:
    text, facts = await _draft(DraftKind.VISIT_MOVED)
    assert "Subject: Your technician visit has moved to Tuesday 12 January 2027 - " in text
    assert "booked for Monday 28 December 2026 has moved to Tuesday 12 January 2027." in text
    assert text.index("We cannot give an arrival time yet.") < text.index("A reply to this email confirms")
    assert facts["new_day"] == "Tuesday 12 January 2027"
    assert facts["old_day"] == "Monday 28 December 2026"
    assert facts["kind"] == "visit_moved"


async def test_visit_moved_needs_both_days() -> None:
    visit = await visit_at(48213)
    with pytest.raises(ValueError):
        first_draft(DraftKind.VISIT_MOVED, visit, RULES, new_day=NEW_DAY)
    with pytest.raises(ValueError):
        notice_facts(DraftKind.VISIT_MOVED, visit, old_day=OLD_DAY)


async def test_facts_for_a_notice() -> None:
    facts = notice_facts(DraftKind.VISIT_NOTICE, await visit_at(48213))
    assert facts == {
        "kind": "visit_notice",
        "contact_name": "Tom Whelan",
        "site_name": "Harbour Street Dental - Level 2, 14 Harbour Street",
        "technician_name": "Daniel Reyes",
        "visit_day": "Monday 28 December 2026",
        "new_day": "",
        "old_day": "",
    }


async def test_the_why_email_asks_politely_and_passes_the_checklist() -> None:
    visit = await visit_at(48213)
    text = first_draft(DraftKind.ASK_WHY, visit, RULES)
    assert not check_notice(text, notice_facts(DraftKind.ASK_WHY, visit))
    assert text.startswith(f"To: [{visit.contact_name}, {visit.site_name}]")
    assert format_day(visit.visit_day) in text
    assert "not been approved" in text
    assert "?" not in text


async def test_the_declined_email_goes_to_the_kam_and_the_cea_with_the_reason_quoted() -> None:
    visit = await visit_at(48213)
    text = first_draft(DraftKind.DECLINED, visit, RULES, reason="We are closing that site.")
    assert text.split("\n")[0] == "To: The KAM and the CEA (staff add the addresses)"
    assert str(visit.job.id) in text
    assert visit.site_name in text
    assert format_day(visit.visit_day) in text
    assert '"We are closing that site."' in text
    assert "@" not in text
    assert not check_notice(text, notice_facts(DraftKind.DECLINED, visit, reason="We are closing that site."))


async def test_the_declined_email_says_when_no_reason_was_given() -> None:
    visit = await visit_at(48213)
    text = first_draft(DraftKind.DECLINED, visit, RULES)
    assert "No reason given" in text
    assert not check_notice(text, notice_facts(DraftKind.DECLINED, visit))


async def test_a_contact_detail_in_the_reason_never_reaches_the_draft() -> None:
    visit = await visit_at(48213)
    reason = "Ring me on 0400 555 027 or write to tom@x.example"
    text = first_draft(DraftKind.DECLINED, visit, RULES, reason=reason)
    assert "0400" not in text
    assert "tom@x.example" not in text
    assert not check_notice(text, notice_facts(DraftKind.DECLINED, visit, reason=reason))


async def test_a_long_reason_is_cut_and_a_multi_line_reason_is_one_line() -> None:
    visit = await visit_at(48213)
    long = first_draft(DraftKind.DECLINED, visit, RULES, reason="a" * 700)
    assert "a" * 600 in long
    assert "a" * 601 not in long
    multi = first_draft(DraftKind.DECLINED, visit, RULES, reason="Line one.\n\n  Line two.\nLine three.")
    assert 'Reason given by the client: "Line one. Line two. Line three."' in multi
