from datetime import date

import pytest

from redmen_ops.rules import load_rules
from redmen_ops.watch.notice_timing import NoticePlan, NoticeWhen, plan_notice

RULES = load_rules().notice
WAIT, SEND, PASSED = NoticeWhen.WAIT, NoticeWhen.SEND, NoticeWhen.PASSED


def plan(visit: date, today: date, issued: date | None = None) -> NoticePlan:
    return plan_notice(issued, today, visit, today, RULES)


def test_more_than_four_weeks_away_waits_until_four_weeks_before() -> None:
    visit = date(2027, 1, 15)  # 40 days after Mon 7 Dec 2026
    assert plan(visit, date(2026, 12, 7)) == NoticePlan(WAIT, date(2026, 12, 18))
    assert plan(visit, date(2026, 12, 18)) == NoticePlan(SEND, date(2026, 12, 18))


@pytest.mark.parametrize("days", [28, 20, 14, 3])
def test_four_weeks_or_less_away_sends_today(days: int) -> None:
    today = date(2026, 12, 14)  # a Monday
    visit = date.fromordinal(today.toordinal() + days)
    assert plan(visit, today) == NoticePlan(SEND, today)


def test_the_issued_date_no_longer_matters() -> None:
    today = date(2026, 12, 14)
    assert plan(date(2026, 12, 31), today, issued=date(2026, 12, 1)) == NoticePlan(SEND, today)


def test_a_weekend_send_day_moves_to_monday_while_still_before_the_visit() -> None:
    # rule 4 (confirmed by Fernando, 10 Dec 2026)
    visit = date(2027, 1, 12)  # 4 weeks before is Tuesday 15 Dec: no weekend here
    assert plan(visit, date(2026, 12, 1)).send_on == date(2026, 12, 15)
    saturday_visit = date(2027, 1, 16)  # 4 weeks before is Saturday 19 Dec, Monday 21 Dec is earlier
    assert plan(saturday_visit, date(2026, 12, 1)) == NoticePlan(WAIT, date(2026, 12, 21))


def test_today_a_saturday_with_a_visit_next_week_waits_for_monday() -> None:
    today = date(2026, 12, 19)  # Saturday
    assert plan(date(2026, 12, 29), today) == NoticePlan(WAIT, date(2026, 12, 21))


def test_a_weekend_notice_is_never_held_past_the_visit() -> None:
    saturday = date(2026, 12, 19)
    assert plan(date(2026, 12, 21), saturday) == NoticePlan(SEND, saturday)  # Monday is the visit day
    assert plan(date(2026, 12, 20), saturday) == NoticePlan(SEND, saturday)  # the visit is tomorrow


@pytest.mark.parametrize("today", [date(2027, 1, 15), date(2027, 1, 16)])
def test_on_or_after_the_visit_day_there_is_nothing_to_tell(today: date) -> None:
    assert plan(date(2027, 1, 15), today) == NoticePlan(PASSED, None)
