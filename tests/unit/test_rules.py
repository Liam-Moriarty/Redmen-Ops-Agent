import pytest
from helpers import deps_at

from redmen_ops.domain.simpro_models import Tag
from redmen_ops.rules import load_rules


def test_rules_load_and_carry_a_version() -> None:
    rules = load_rules()
    assert rules.version == "rules.v1"
    assert (rules.stale_status_minutes, rules.no_arrival_minutes, rules.look_minutes) == (20, 90, 10)
    assert rules.watch_days_ahead == 28
    assert rules.sick_activity_names == ("Sick Leave", "Off Sick")
    assert list(rules.job_kinds) == ["repair", "fire_detection_test", "sprinkler_test", "general"]
    assert rules.job_kinds["sprinkler_test"].needs_test_form is True
    assert rules.job_kinds["general"].keywords == ()


@pytest.mark.parametrize(
    ("job_id", "kind"), [(20417, "fire_detection_test"), (20418, "repair"), (20419, "sprinkler_test")]
)
async def test_job_kind_by_name_and_tag(job_id: int, kind: str) -> None:
    deps = deps_at("10:30")
    job = await deps.simpro.get_job(job_id)
    assert job is not None
    assert deps.rules.job_kind_of(job) == kind


async def test_an_unmatched_job_is_general() -> None:
    deps = deps_at("10:30")
    job = await deps.simpro.get_job(20418)
    assert job is not None
    plain = job.model_copy(update={"name": "Quarterly walk-through", "tags": []})
    assert deps.rules.job_kind_of(plain) == "general"
    assert deps.rules.notice_lines_for(plain) == ("The technician will attend to carry out the service.",)


async def test_a_tag_alone_can_decide_the_kind() -> None:
    deps = deps_at("10:30")
    job = await deps.simpro.get_job(20418)
    assert job is not None
    tagged = job.model_copy(
        update={"name": "Visit", "tags": [Tag.model_validate({"ID": 1, "Name": "Sprinkler"})]}
    )
    assert deps.rules.job_kind_of(tagged) == "sprinkler_test"


async def test_a_job_matching_both_test_kinds_gets_both_lines_fire_first() -> None:
    deps = deps_at("10:30")
    job = await deps.simpro.get_job(20417)  # "Monthly fire detection and sprinkler test"
    assert job is not None
    assert deps.rules.notice_lines_for(job) == (
        "The fire alarm may sound briefly during testing.",
        "Water to the sprinkler system may be isolated for a short time during testing.",
    )


async def test_a_repair_gets_its_own_line() -> None:
    deps = deps_at("10:30")
    job = await deps.simpro.get_job(20418)
    assert job is not None
    assert deps.rules.notice_lines_for(job) == ("The technician will attend to carry out the repair work.",)


REPAIR_LINE = "The technician will attend to carry out the repair work."


async def test_a_call_out_with_alarm_in_the_name_is_a_repair_not_a_test() -> None:
    deps = deps_at("10:30")
    job = await deps.simpro.get_job(20422)  # "Call-out - alarm panel fault"
    assert job is not None
    assert deps.rules.job_kind_of(job) == "repair"
    assert deps.rules.job_kinds["repair"].needs_test_form is False
    assert deps.rules.notice_lines_for(job) == (REPAIR_LINE,)


async def test_a_sprinkler_repair_is_a_repair_with_only_the_repair_line() -> None:
    deps = deps_at("10:30")
    job = await deps.simpro.get_job(20418)
    assert job is not None
    named = job.model_copy(update={"name": "Sprinkler repair", "tags": []})
    assert deps.rules.job_kind_of(named) == "repair"
    assert deps.rules.notice_lines_for(named) == (REPAIR_LINE,)


async def test_the_kinds_are_checked_repair_first() -> None:
    assert list(deps_at("10:30").rules.job_kinds) == [
        "repair",
        "fire_detection_test",
        "sprinkler_test",
        "general",
    ]


def test_the_notice_and_scheduling_rules_load() -> None:
    rules = load_rules()
    assert rules.notice.window_max_days == 28
    assert rules.notice.window_min_days == 14
    assert rules.notice.quote_max_chars == 200
    assert not hasattr(rules.notice, "no_notice_phrases")
    assert "call before" in rules.notice.call_request_phrases
    assert rules.scheduling.full_day_hours == 8.0
    assert rules.scheduling.propose_count == 3
    assert rules.scheduling.waiting_stage == "Pending"
    assert rules.scheduling.working_days == (0, 1, 2, 3, 4)
    assert rules.scheduling.technician_word == "Technician"
    assert rules.scheduling.days_ahead_without_due == 28
    assert rules.scheduling.issued_days_back == 14


async def _named(name: str):  # type: ignore[no-untyped-def]
    deps = deps_at("10:30")
    job = await deps.simpro.get_job(20418)
    assert job is not None
    return deps.rules, job.model_copy(update={"name": name, "tags": []})


async def test_repair_kind_is_urgent_and_fire_trip_is_a_repair() -> None:
    rules, trip = await _named("Fire trip at main panel")
    assert rules.job_kind_of(trip) == "repair"
    assert rules.is_urgent(trip) is True
    rules, monthly = await _named("Monthly sprinkler test")
    assert rules.is_urgent(monthly) is False


async def test_urgent_wins_over_a_test_keyword() -> None:
    rules, job = await _named("Sprinkler fault call-out")
    assert rules.job_kind_of(job) == "repair"
    assert rules.is_urgent(job) is True


async def test_requirements_come_from_the_kind() -> None:
    rules, monthly = await _named("Monthly sprinkler test")
    assert rules.requirements_of(monthly) == (("Monthly testing: pumps / sprinklers",), ())
    rules, general = await _named("Quarterly walk-through")
    assert rules.requirements_of(general) == ((), ())


def test_notice_rules_have_reply_and_warning_values() -> None:
    notice = load_rules().notice
    assert notice.reply_max_chars == 4000
    assert notice.approval_warning_days == 2


@pytest.mark.parametrize(
    ("name", "kind"),
    [
        ("Default panel settings check", "general"),  # "fault" inside "default" is not the word fault
        ("Alarmist signage review", "general"),  # "alarm" inside another word is not the word alarm
        ("Sprinklered building walk-through", "general"),
        ("Panel fault", "repair"),
        ("Faults on level 2", "repair"),  # a plural is the same word
        ("Call-out to the pump room", "repair"),
        ("Call out to the pump room", "repair"),
        ("Urgent call  out", "repair"),  # spaces between the words do not matter
        ("Fire trip at reception", "repair"),
        ("Monthly alarm test", "fire_detection_test"),
        ("Sprinklers: monthly test", "sprinkler_test"),
    ],
)
async def test_keywords_match_whole_words_only(name: str, kind: str) -> None:
    deps = deps_at("10:30")
    job = await deps.simpro.get_job(20418)
    assert job is not None
    plain = job.model_copy(update={"name": name, "tags": []})
    assert deps.rules.job_kind_of(plain) == kind
