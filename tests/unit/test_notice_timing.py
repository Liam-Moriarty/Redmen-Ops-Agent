from datetime import date

import pytest

from redmen_ops.rules import load_rules
from redmen_ops.watch.notice_timing import NoticePlan, NoticeWhen, plan_notice

RULES = load_rules().notice
WAIT, SEND, TOO_LATE = NoticeWhen.WAIT, NoticeWhen.SEND, NoticeWhen.TOO_LATE


def plan(issued: date | None, seen: date, visit: date, today: date) -> NoticePlan:
    return plan_notice(issued, seen, visit, today, RULES)


def test_more_than_four_weeks_away_waits_until_four_weeks_before() -> None:
    issued = date(2026, 12, 1)
    visit = date(2027, 1, 15)
    assert plan(issued, issued, visit, date(2026, 12, 10)) == NoticePlan(WAIT, date(2026, 12, 18))
    assert plan(issued, issued, visit, date(2026, 12, 18)) == NoticePlan(SEND, date(2026, 12, 18))


def test_two_to_four_weeks_away_sends_straight_away() -> None:
    day = date(2026, 12, 14)
    assert plan(day, day, date(2027, 1, 7), day) == NoticePlan(SEND, day)


@pytest.mark.parametrize("visit", [date(2027, 1, 11), date(2026, 12, 28)])
def test_exactly_28_and_exactly_14_days_send_straight_away(visit: date) -> None:
    day = date(2026, 12, 14)
    assert plan(day, day, visit, day) == NoticePlan(SEND, day)


def test_under_two_weeks_sends_two_days_after_the_job_came_in() -> None:
    day = date(2026, 12, 21)
    visit = date(2026, 12, 31)
    assert plan(day, day, visit, day) == NoticePlan(WAIT, date(2026, 12, 23))
    assert plan(day, day, visit, date(2026, 12, 23)) == NoticePlan(SEND, date(2026, 12, 23))


def test_no_room_for_the_late_notice_is_too_late() -> None:
    day = date(2026, 12, 29)
    assert plan(day, day, date(2026, 12, 31), day) == NoticePlan(TOO_LATE, None)


def test_booked_after_the_notice_day_is_worked_out_from_the_booking_day() -> None:
    # rule 1 (confirmed by Fernando, 10 Dec 2026)
    issued, seen = date(2026, 12, 1), date(2026, 12, 9)
    assert plan(issued, seen, date(2026, 12, 14), seen) == NoticePlan(SEND, seen)
    assert plan(issued, seen, date(2026, 12, 10), seen) == NoticePlan(TOO_LATE, None)


def test_a_job_with_no_issued_date_counts_from_the_booking_day() -> None:
    seen = date(2026, 12, 14)
    assert plan(None, seen, date(2027, 1, 7), seen) == NoticePlan(SEND, seen)


def test_a_weekend_send_day_moves_to_monday() -> None:
    # rule 4 (confirmed by Fernando, 10 Dec 2026)
    day = date(2026, 12, 24)  # a Thursday: the late notice day is Saturday 26 Dec
    got = plan(day, day, date(2027, 1, 4), day)
    assert got == NoticePlan(WAIT, date(2026, 12, 28))


def test_a_weekend_send_day_with_a_monday_visit_is_too_late() -> None:
    day = date(2026, 12, 24)
    assert plan(day, day, date(2026, 12, 28), day) == NoticePlan(TOO_LATE, None)


@pytest.mark.parametrize("today", [date(2027, 1, 15), date(2027, 1, 16)])
def test_on_or_after_the_visit_day_is_too_late(today: date) -> None:
    issued = date(2026, 12, 1)
    assert plan(issued, issued, date(2027, 1, 15), today) == NoticePlan(TOO_LATE, None)
