"""Phase 1 reader for Simpro: the made-up records, showing only what has happened by the clock's "now".

Rules, all against `clock.now()`:
- a mobile status is visible once Simpro has received it (`DateSynced`);
- a work order exists once it has a visible status; its note and signatures show after its `DateModified`;
- an attachment shows from its `DateAdded`;
- leave is planned ahead and always shows, except sick leave, which is plotted on the day (`DateModified`);
- a moved visit shows its old date until the schedule log says it was moved;
- a job is listed from the day it was issued.
"""

from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta
from pathlib import Path

from redmen_ops.clock import Clock
from redmen_ops.domain.simpro_models import (
    ActivitySchedule,
    Attachment,
    Employee,
    Job,
    MobileSignatures,
    MobileStatusLog,
    Schedule,
    ScheduleLog,
    Site,
    WorkOrder,
)
from redmen_ops.fixtures import BASE_DAY, load_fixture_set

_MOVED = re.compile(r"changed from (\d{4}-\d{2}-\d{2}) to (\d{4}-\d{2}-\d{2})")
_HREF_WORK_ORDER = re.compile(r"/jobs/(\d+)/sections/\d+/costCenters/(\d+)/workOrders/(\d+)")


def _parts_of(href: str) -> tuple[int, int, int]:
    """(job id, cost center id, work order id) from the link Simpro puts on a record."""
    found = _HREF_WORK_ORDER.search(href)
    if found is None:
        raise ValueError("a record has no work order link")
    return int(found.group(1)), int(found.group(2)), int(found.group(3))


def _work_order_of(href: str) -> int:
    return _parts_of(href)[2]


HANDED_OVER_FILE = "handed-over-jobs.json"


class FixtureSimpro:
    def __init__(self, directory: Path, clock: Clock, anchor: date, handed_over: Path | None = None) -> None:
        """`handed_over` is a file of jobs added while the service runs (the stand-in for COPS creating a
        job in Simpro). It is read on every call, so a new job shows without a restart."""
        data = load_fixture_set(directory, anchor)
        self._photos = directory / "photos"
        self._handed_over = handed_over
        self._clock = clock
        self._shift = anchor - BASE_DAY
        self._schedules = [Schedule.model_validate(r) for r in data["schedules"]]
        self._logs = [ScheduleLog.model_validate(r) for r in data["schedule_logs"]]
        self._jobs = {r["ID"]: Job.model_validate(r) for r in data["jobs"]}
        # only what the models hold is kept: a site's private notes, for one, are dropped on reading
        self._sites = {r["ID"]: Site.model_validate(r) for r in data["sites"]}
        self._statuses = [MobileStatusLog.model_validate(r) for r in data["mobile_status"]]
        # a work order is tied to its job and cost center by the link Simpro puts on each record
        self._work_orders: list[tuple[int, int, WorkOrder]] = []
        for record in data["work_orders"]:
            job_id, cost_center_id, _ = _parts_of(record["_href"])
            self._work_orders.append((job_id, cost_center_id, WorkOrder.model_validate(record)))
        self._attachments: list[tuple[int, Attachment]] = []
        for record in data["attachments"]:
            owner = _work_order_of(record["_href"])
            self._attachments.append((owner, Attachment.model_validate(record)))
        self._signatures: dict[int, MobileSignatures] = {}
        for record in data["signatures"]:
            owner = _work_order_of(record["_href"])
            self._signatures[owner] = MobileSignatures.model_validate(record)
        self._activities = [ActivitySchedule.model_validate(r) for r in data["activity_schedules"]]
        self._activity_modified = {r["ID"]: r["DateModified"] for r in data["activity_schedules"]}
        # the four columns the employees list is read with; contact details are dropped on reading
        self._employees = [Employee.model_validate(r) for r in data["employees"]]

    def _now(self) -> datetime:
        return self._clock.now()

    # schedules

    def _as_of_now(self, schedule: Schedule) -> Schedule:
        """The schedule as Simpro showed it now: before a logged move it still has its old date."""
        for log in self._logs:
            moved = _MOVED.search(log.message)
            if log.schedule_id != schedule.id or moved is None or self._now() >= log.date_logged:
                continue
            old = date.fromisoformat(moved.group(1)) + self._shift
            blocks = [
                b.model_copy(
                    update={
                        "iso_start": datetime.combine(old, b.iso_start.timetz()),
                        "iso_end": datetime.combine(old, b.iso_end.timetz()),
                    }
                )
                for b in schedule.blocks
            ]
            return schedule.model_copy(
                update={
                    "date": old,
                    "blocks": blocks,
                    "date_modified": log.date_logged - timedelta(days=1),
                }
            )
        return schedule

    async def list_schedules(self, date_from: date, date_to: date) -> list[Schedule]:
        seen = (self._as_of_now(s) for s in self._schedules if s.type == "job")
        found = [s for s in seen if date_from <= s.date <= date_to]
        return sorted(found, key=lambda s: (s.date, s.id))

    async def get_schedule(self, schedule_id: int) -> Schedule | None:
        for schedule in self._schedules:
            if schedule.id == schedule_id:
                return self._as_of_now(schedule)
        return None

    # jobs and sites

    def _issued(self, job: Job) -> bool:
        return job.date_issued is None or job.date_issued <= self._now().date()

    def _all_jobs(self) -> dict[int, Job]:
        if self._handed_over is None:
            return self._jobs
        try:
            records = json.loads(self._handed_over.read_text(encoding="utf-8"))
        except (FileNotFoundError, ValueError):
            return self._jobs
        added = {r["ID"]: Job.model_validate(r) for r in records if isinstance(r, dict)}
        return {**added, **self._jobs}  # a made-up record is never replaced by an added one

    async def list_jobs(self) -> list[Job]:
        return sorted((j for j in self._all_jobs().values() if self._issued(j)), key=lambda j: j.id)

    async def get_job(self, job_id: int) -> Job | None:
        return self._all_jobs().get(job_id)

    async def get_site(self, site_id: int) -> Site | None:
        return self._sites.get(site_id)

    # the technician's progress

    def _visible_statuses(self) -> list[MobileStatusLog]:
        return [s for s in self._statuses if s.date_synced <= self._now()]

    async def list_mobile_status(self, since: datetime) -> list[MobileStatusLog]:
        found = [s for s in self._visible_statuses() if s.date_synced >= since]
        return sorted(found, key=lambda s: (s.date_synced, s.id))

    async def get_work_order(self, schedule: Schedule) -> WorkOrder | None:
        started = {s.work_order.id for s in self._visible_statuses()}
        for job_id, cost_center_id, order in self._work_orders:
            if (
                job_id == schedule.job_id
                and cost_center_id == schedule.cost_center_id
                and order.staff.id == schedule.staff.id
                and order.work_order_date == schedule.date
                and order.id in started
            ):
                if order.date_modified <= self._now():
                    return order
                return order.model_copy(update={"description_notes": ""})
        return None

    def _order_is_complete(self, work_order_id: int) -> bool:
        return any(o.id == work_order_id and o.date_modified <= self._now() for _, _, o in self._work_orders)

    async def list_attachments(self, work_order_id: int) -> list[Attachment]:
        found = [
            a for owner, a in self._attachments if owner == work_order_id and a.date_added <= self._now()
        ]
        return sorted(found, key=lambda a: (a.date_added, a.id))

    async def get_photo(self, work_order_id: int, attachment_id: str) -> bytes | None:
        """The photo itself; None for a photo the made-up records only name."""
        for attachment in await self.list_attachments(work_order_id):
            if attachment.id == attachment_id:
                path = self._photos / Path(attachment.filename).name
                return path.read_bytes() if path.is_file() else None
        return None

    async def get_signatures(self, work_order_id: int) -> MobileSignatures | None:
        if not self._order_is_complete(work_order_id):
            return None
        return self._signatures.get(work_order_id)

    async def list_activity_schedules(self, staff_id: int, day: date) -> list[ActivitySchedule]:
        found = []
        for activity in self._activities:
            if activity.staff.id != staff_id or activity.date != day:
                continue
            modified = datetime.fromisoformat(self._activity_modified[activity.id])
            if activity.activity_name == "Sick Leave" and modified > self._now():
                continue
            found.append(activity)
        return sorted(found, key=lambda a: a.id)

    # who works here

    async def list_employees(self) -> list[Employee]:
        """Every employee, archived ones included: the caller decides who may be proposed."""
        return sorted(self._employees, key=lambda e: e.id)
