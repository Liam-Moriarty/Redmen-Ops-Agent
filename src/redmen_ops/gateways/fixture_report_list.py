"""The list of who asks for reports, as it is before staff change it: the made-up list, or an empty one."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from redmen_ops.domain.report_request_models import ReportRequest
from redmen_ops.fixtures import load_fixture_set


class FixtureReportList:
    def __init__(self, directory: Path, anchor: date) -> None:
        records = load_fixture_set(directory, anchor)["report_requests"]
        self._rows = [ReportRequest.model_validate(r) for r in records]

    async def list_report_requests(self) -> list[ReportRequest]:
        return list(self._rows)


class NoReportList:
    """Nobody is on the list yet (Simpro UAT: the made-up client numbers mean nothing there)."""

    async def list_report_requests(self) -> list[ReportRequest]:
        return []
