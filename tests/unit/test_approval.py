from datetime import date

import pytest

from redmen_ops.rules import load_rules
from redmen_ops.watch.approval import needs_warning, warning_day

RULES = load_rules()
MONDAY = date(2027, 1, 11)
THURSDAY = date(2027, 1, 7)


def test_a_monday_visit_warns_on_the_thursday_before() -> None:
    assert warning_day(MONDAY, RULES) == THURSDAY
    assert not needs_warning(MONDAY, date(2027, 1, 6), "waiting", False, RULES)
    assert needs_warning(MONDAY, THURSDAY, "waiting", False, RULES)
    assert needs_warning(MONDAY, date(2027, 1, 10), "waiting", False, RULES)  # the weekend still warns


def test_a_wednesday_visit_warns_on_the_monday() -> None:
    assert warning_day(date(2027, 1, 13), RULES) == date(2027, 1, 11)


def test_no_warning_on_or_after_the_visit_day() -> None:
    assert not needs_warning(MONDAY, MONDAY, "waiting", False, RULES)
    assert not needs_warning(MONDAY, date(2027, 1, 12), "waiting", False, RULES)


@pytest.mark.parametrize("state", ["approved", "declined", None])
def test_no_warning_unless_the_visit_waits_for_the_client(state: str | None) -> None:
    assert not needs_warning(MONDAY, THURSDAY, state, False, RULES)  # type: ignore[arg-type]


def test_no_warning_for_an_urgent_job() -> None:
    assert not needs_warning(MONDAY, THURSDAY, "waiting", True, RULES)
