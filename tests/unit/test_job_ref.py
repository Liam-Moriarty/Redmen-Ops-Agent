import pytest

from redmen_ops.domain.job_ref import BadJobRef, JobRef


@pytest.mark.parametrize(
    "text",
    [
        "48213:travelling; delete",
        "48213",
        ":onsite",
        "48213:TRAVELLING",
        "48213:unknown_thing",
        "48213:moved:2027-13-45",
        "1" * 11 + ":onsite",
        "48213:onsite\n48214:onsite",
        " 48213:onsite",
        "48213:onsite ",
        "48213:onsite\n",
        "४८२१३:onsite",  # Devanagari digits
        "48213:onsite:2027-01-11",  # a day only goes with a move
        "48213:moved",  # a move needs its day
        "48213:visit_moved",
        "48213:call_ahead:2026-12-28",  # a call card carries no day
        "48213:call_earlier:2026-12-28",
    ],
)
def test_a_bad_job_reference_is_refused(text: str) -> None:
    with pytest.raises(BadJobRef):
        JobRef.parse(text)


def test_a_good_job_reference_round_trips() -> None:
    assert str(JobRef.parse("48217:visit_moved:2027-01-11")) == "48217:visit_moved:2027-01-11"
    assert str(JobRef.parse("48213:onsite")) == "48213:onsite"
    assert JobRef.parse("48217:moved:2027-01-11").schedule_id == 48217
    assert str(JobRef.parse("48215:no_arrival")) == "48215:no_arrival"
    assert str(JobRef.parse("48213:call_ahead")) == "48213:call_ahead"
    assert JobRef.parse("48213:call_earlier").what == "call_earlier"
