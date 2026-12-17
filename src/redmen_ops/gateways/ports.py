"""The ports: what the rest of the service may ask of Simpro and Redadair Forms. Reads only, by design."""

from __future__ import annotations

from datetime import date, datetime
from typing import Protocol

from redmen_ops.domain.forms_models import TestForm
from redmen_ops.domain.report_request_models import ReportRequest
from redmen_ops.domain.simpro_models import (
    ActivitySchedule,
    Attachment,
    Employee,
    Job,
    MobileSignatures,
    MobileStatusLog,
    Schedule,
    Site,
    WorkOrder,
)
from redmen_ops.domain.whiteboard_models import Qualifications


class SimproReader(Protocol):
    async def list_schedules(self, date_from: date, date_to: date) -> list[Schedule]: ...

    async def get_schedule(self, schedule_id: int) -> Schedule | None: ...

    async def list_jobs(self) -> list[Job]: ...

    async def get_job(self, job_id: int) -> Job | None: ...

    async def get_site(self, site_id: int) -> Site | None: ...

    async def list_mobile_status(self, since: datetime) -> list[MobileStatusLog]: ...

    async def get_work_order(self, schedule: Schedule) -> WorkOrder | None: ...

    async def list_attachments(self, work_order_id: int) -> list[Attachment]: ...

    async def get_photo(self, work_order_id: int, attachment_id: str) -> bytes | None:
        """The photo itself, or None when it cannot be read."""
        ...

    async def get_signatures(self, work_order_id: int) -> MobileSignatures | None: ...

    async def list_activity_schedules(self, staff_id: int, day: date) -> list[ActivitySchedule]: ...

    async def list_employees(self) -> list[Employee]: ...


class FormsReader(Protocol):
    async def get_test_form(self, job_id: int, visit_date: date) -> TestForm | None: ...


class QualificationsReader(Protocol):
    """The Whiteboard list of technician qualifications. None: there is no such list (as on Simpro UAT)."""

    async def list_qualifications(self) -> list[Qualifications] | None: ...


class ReportListReader(Protocol):
    """Who asks for a test sheet or a service report, before staff change the list."""

    async def list_report_requests(self) -> list[ReportRequest]: ...
