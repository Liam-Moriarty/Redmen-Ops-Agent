"""Who asks for a test sheet or a service report, and whether one visit is covered."""

from datetime import date
from typing import Any

import pytest
from helpers import deps_at

from redmen_ops.domain.report_request_models import ReportRequest
from redmen_ops.domain.simpro_models import Job
from redmen_ops.gateways.fixture_report_list import NoReportList
from redmen_ops.rules import load_rules
from redmen_ops.watch.report_list import frequencies_of, is_test, report_list, wanted

RULES = load_rules()


def job(name: str, customer: int | None = 520, site: int = 3393) -> Job:
    record: dict[str, Any] = {"ID": 1, "Name": name, "Site": {"ID": site, "Name": "A site"}}
    if customer is not None:
        record["Customer"] = {"ID": customer, "CompanyName": "Never kept"}
    return Job.model_validate(record)


def entry(
    when: str, level: str = "client", document: str = "Test sheet", customer: int = 520, **more: Any
) -> ReportRequest:
    return ReportRequest.model_validate(
        {
            "ID": 1,
            "Level": level,
            "CustomerID": customer,
            "Document": document,
            "When": when,
            "AddedOn": "2026-12-01",
            **more,
        }
    )


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Monthly fire detection test", {"monthly"}),
        ("6 monthly sprinkler test", {"6-month"}),
        ("6-month sprinkler test", {"6-month"}),
        ("Six monthly hydrant flow test", {"6-month"}),
        ("Half-yearly sprinkler test", {"6-month"}),
        ("Semi-annual sprinkler test", {"6-month"}),
        ("Annual sprinkler test", {"annual"}),
        ("12 monthly sprinkler test", {"annual"}),
        ("Yearly fire detection test", {"annual"}),
        ("Monthly and annual fire detection test", {"monthly", "annual"}),
        ("Sprinkler system test", set()),
        ("", set()),
    ],
)
def test_how_often_a_test_is_read_from_the_job_name(name: str, expected: set[str]) -> None:
    assert frequencies_of(job(name)) == expected


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Monthly fire detection test", True),
        ("6 monthly hydrant flow test", True),  # no job kind of its own, but it is a test
        ("Repair of faulty smoke detector heads", False),
        ("Repair and test of alarm panel fault", False),  # urgent work is never a test
        ("Annual service of portable fire extinguishers", False),
        ("Installation of the latest detectors", False),  # "latest" is not "test"
    ],
)
def test_what_counts_as_a_test(name: str, expected: bool) -> None:
    assert is_test(job(name), RULES) is expected


@pytest.mark.parametrize(
    ("name", "when", "expected"),
    [
        ("Monthly fire detection test", "Every monthly test", True),
        ("Monthly fire detection test", "Every annual test", False),
        ("6 monthly sprinkler test", "Every monthly test", False),
        ("6 monthly sprinkler test", "Every 6-month test", True),
        ("Annual sprinkler test", "Every annual test", True),
        ("Annual sprinkler test", "Every test", True),
        ("Monthly fire detection test", "Every visit", True),
        ("Repair of a valve", "Every visit", False),  # no test, so no test sheet to send
        ("Repair of a valve", "Every test", False),
    ],
)
def test_how_often_an_entry_asks_for_a_test_sheet(name: str, when: str, expected: bool) -> None:
    found = wanted(48213, job(name), [entry(when)], RULES)
    assert found.test_sheet is expected and found.service_report is False
    assert found.how_often_unclear is False


def test_a_test_that_does_not_say_how_often_counts_and_is_marked_unclear() -> None:
    found = wanted(48213, job("Sprinkler system test"), [entry("Every monthly test")], RULES)
    assert found.test_sheet and found.how_often_unclear
    sure = wanted(48213, job("Sprinkler system test"), [entry("Every test")], RULES)
    assert sure.test_sheet and not sure.how_often_unclear


def test_each_level_covers_only_its_own_visits() -> None:
    monthly = job("Monthly fire detection test")
    site = entry("Every test", "site", SiteID=3393)
    visit = entry("This visit only", "visit", SiteID=3393, VisitID=48213)
    assert wanted(48213, monthly, [site], RULES).test_sheet
    assert not wanted(48213, job("Monthly test", site=3399), [site], RULES).test_sheet
    assert wanted(48213, monthly, [visit], RULES).test_sheet
    assert not wanted(48214, monthly, [visit], RULES).test_sheet
    assert not wanted(48213, job("Monthly test", customer=521), [entry("Every test")], RULES).test_sheet
    assert not wanted(48213, job("Monthly test", customer=None), [entry("Every test")], RULES).test_sheet
    assert not wanted(48213, monthly, [], RULES).any


def test_a_service_report_is_asked_for_apart_from_the_test_sheet() -> None:
    both = [entry("Every test"), entry("Every visit", document="Service report")]
    found = wanted(48213, job("Monthly fire detection test"), both, RULES)
    assert found.test_sheet and found.service_report
    repair = wanted(48213, job("Repair of a valve"), both, RULES)
    assert repair.service_report and not repair.test_sheet


def test_only_the_number_of_the_customer_is_kept() -> None:
    assert "Never kept" not in repr(job("Monthly test"))


async def test_the_list_is_filled_once_and_staff_changes_stay() -> None:
    deps = deps_at("07:00")
    first = await report_list(deps)
    assert first and first == await report_list(deps)
    deps.ledger.remove_report_request(first[0].id, "Jane Doe")
    assert [r.id for r in await report_list(deps)] == [r.id for r in first[1:]]
    added = deps.ledger.add_report_request(entry("Every test", "site", SiteID=3393), "Jane Doe")
    assert added not in {r.id for r in first}
    assert (await report_list(deps))[-1].id == added


async def test_an_empty_list_stays_empty() -> None:
    from dataclasses import replace

    deps = replace(deps_at("07:00"), reports=NoReportList())
    assert await report_list(deps) == []


async def test_the_same_entry_is_not_added_twice() -> None:
    deps = deps_at("07:00")
    one = entry("Every test", "site", SiteID=3399)
    first = deps.ledger.add_report_request(one, "Jane Doe")
    assert first is not None
    again = one.model_copy(update={"added_on": date(2026, 12, 5)})
    assert deps.ledger.add_report_request(again, "Jane Doe") is None
