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
    assert list(rules.job_kinds) == ["fire_detection_test", "sprinkler_test", "repair", "general"]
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
