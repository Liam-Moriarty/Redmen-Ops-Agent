"""Who asks for a test sheet or a service report, and what one visit is therefore due.

The list is kept in the ledger: filled once from the starting list, then changed by staff on a card.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass

from redmen_ops.deps import Deps
from redmen_ops.domain.report_request_models import ReportRequest
from redmen_ops.domain.simpro_models import Job
from redmen_ops.rules import Rules
from redmen_ops.watch.assemble import safe_text

MONTHLY, SIX_MONTH, ANNUAL = "monthly", "6-month", "annual"
_OF_WHEN = {"Every monthly test": MONTHLY, "Every 6-month test": SIX_MONTH, "Every annual test": ANNUAL}

# Read in this order, each taken out of the text before the next: "6 monthly" is not monthly, and
# "semi-annual" is not annual.
_FREQUENCIES: tuple[tuple[str, re.Pattern[str]], ...] = (
    (SIX_MONTH, re.compile(r"\b(?:6|six)[ -]?month(?:s|ly)?\b|\bhalf[ -]?yearly\b|\bsemi[ -]?annual\b")),
    (ANNUAL, re.compile(r"\b(?:12|twelve)[ -]?month(?:s|ly)?\b|\bannual(?:ly)?\b|\byearly\b")),
    (MONTHLY, re.compile(r"\bmonthly\b")),
)
_TEST_WORD = re.compile(r"\btest(?:s|ing)?\b")


@dataclass(frozen=True)
class Wanted:
    test_sheet: bool = False
    service_report: bool = False
    how_often_unclear: bool = False  # the test sheet counts, but the job name does not say how often it is

    @property
    def any(self) -> bool:
        return self.test_sheet or self.service_report


def _text_of(job: Job) -> str:
    return " ".join([job.name, *(tag.name for tag in job.tags)]).lower()


def frequencies_of(job: Job) -> frozenset[str]:
    """How often the job's test is done, from its name and tags; empty when they do not say."""
    text = _text_of(job)
    found = set()
    for name, pattern in _FREQUENCIES:
        text, hits = pattern.subn(" ", text)
        if hits:
            found.add(name)
    return frozenset(found)


def is_test(job: Job, rules: Rules) -> bool:
    """A monthly, 6-month or annual test. Urgent work (a repair, a call-out) never is."""
    kind = rules.job_kinds[rules.job_kind_of(job)]
    return kind.needs_test_form or (not kind.urgent and _TEST_WORD.search(_text_of(job)) is not None)


def covers(entry: ReportRequest, schedule_id: int, job: Job) -> bool:
    """Whether the entry is about this visit, its site or its client."""
    if entry.level == "visit":
        return entry.visit_id == schedule_id
    if entry.level == "site":
        return entry.site_id == job.site.id
    return job.customer is not None and entry.customer_id == job.customer.id


def wanted(schedule_id: int, job: Job, entries: Iterable[ReportRequest], rules: Rules) -> Wanted:
    test = is_test(job, rules)
    often = frequencies_of(job)
    report = sure = unclear = False
    for entry in entries:
        if not covers(entry, schedule_id, job):
            continue
        asked = _OF_WHEN.get(entry.when)
        in_time = test if entry.when == "Every test" or asked is not None else True
        if asked is not None and often and asked not in often:
            in_time = False
        if not in_time:
            continue
        if entry.document == "Service report":
            report = True
        elif test and asked is not None and not often:
            unclear = True
        elif test:
            sure = True
    return Wanted(test_sheet=sure or unclear, service_report=report, how_often_unclear=unclear and not sure)


async def report_list(deps: Deps) -> list[ReportRequest]:
    """The list as it stands, oldest entry first."""
    if not deps.ledger.report_list_filled():
        deps.ledger.fill_report_list(await deps.reports.list_report_requests())
    return deps.ledger.report_list()


async def named_report_list(deps: Deps) -> list[tuple[ReportRequest, str]]:
    """The list, each entry with a name staff know. A client is named by its sites only."""
    entries = await report_list(deps)
    by_site: dict[int, str] = {}
    by_client: dict[int, list[str]] = {}
    for job in await deps.simpro.list_jobs():
        name = by_site.setdefault(job.site.id, safe_text(job.site.name))
        if job.customer is not None and name not in by_client.setdefault(job.customer.id, []):
            by_client[job.customer.id].append(name)
    named = []
    for entry in entries:
        if entry.level == "client":
            name = ", ".join(sorted(by_client.get(entry.customer_id, [])))
        else:
            name = by_site.get(entry.site_id or 0, "")
        named.append((entry, name or "a site I can't see"))
    return named
