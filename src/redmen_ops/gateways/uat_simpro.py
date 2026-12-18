"""The Simpro UAT reader: replays a past day of real visits through Redadair's read-only MCP server.

UAT holds history, so a replay starts the hand-driven clock at 07:00 on a chosen past day (the replay day) and
shows only what had happened by the clock's "now", the same as the made-up reader. Rules:
- **Which visits:** job schedules only, from the day before the replay day to 14 days after it. Of each day,
  the first `max_visits` by start time (then schedule id). Any other schedule does not exist for this reader.
- **Jobs:** `list_jobs` gives the jobs of the kept visits issued by today (by the clock).
- **Progress:** statuses, the work note and the signatures are rebuilt from each job's timeline
  (`uat_translate.py`), for visits up to today only; each shows from its own time.
- **Not read in this version:** photos, leave and sickness, the employees list and the test form. Those reads
  answer empty, which the crews already handle.

Every record is fetched once per process and kept in memory (UAT's past does not change); a failed fetch is
not kept, so the next look tries again. Nothing from UAT is logged.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta
from typing import Any

from redmen_ops.clock import Clock
from redmen_ops.domain.forms_models import TestForm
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
from redmen_ops.gateways.mcp_client import McpReader
from redmen_ops.gateways.uat_translate import (
    job_of,
    schedule_of,
    signatures_of,
    site_of,
    statuses_of,
    work_order_of,
)

DAYS_BEFORE = 1
DAYS_AFTER = 14
MAX_DAYS_PER_REQUEST = 31
PAGE_SIZE = 100
MAX_PAGES = 50  # a guard against a server that never says it is done


class UatSimpro:
    def __init__(self, mcp: McpReader, clock: Clock, replay_day: date, max_visits: int) -> None:
        self._mcp = mcp
        self._clock = clock
        self._first_day = replay_day - timedelta(days=DAYS_BEFORE)
        self._last_day = replay_day + timedelta(days=DAYS_AFTER)
        self._max_visits = max_visits
        self._kept: dict[int, Schedule] | None = None
        self._jobs: dict[int, Job] = {}
        self._sites: dict[int, Site] = {}
        self._timelines: dict[int, list[dict[str, Any]]] = {}

    def _now(self) -> datetime:
        return self._clock.now()

    # fetching, once each

    async def _pages(self, tool: str, key: str, **arguments: object) -> list[dict[str, Any]]:
        found: list[dict[str, Any]] = []
        for page in range(1, MAX_PAGES + 1):
            answer = await self._mcp.call(tool, page=page, page_size=PAGE_SIZE, **arguments)
            found.extend(r for r in answer.get(key) or [] if isinstance(r, dict))
            if not (answer.get("page") or {}).get("has_more"):
                break
        return found

    async def _kept_visits(self) -> dict[int, Schedule]:
        if self._kept is not None:
            return self._kept
        records: list[dict[str, Any]] = []
        start = self._first_day
        while start <= self._last_day:
            end = min(start + timedelta(days=MAX_DAYS_PER_REQUEST - 1), self._last_day)
            records += await self._pages(
                "simprouat_list_schedules", "schedules", date_from=start.isoformat(), date_to=end.isoformat()
            )
            start = end + timedelta(days=1)
        by_day: dict[date, list[Schedule]] = defaultdict(list)
        for record in records:
            if record.get("type") == "job":
                schedule = schedule_of(record)
                if self._first_day <= schedule.date <= self._last_day:
                    by_day[schedule.date].append(schedule)
        kept: dict[int, Schedule] = {}
        for day_schedules in by_day.values():
            unique = {s.id: s for s in day_schedules}.values()
            first = sorted(
                unique, key=lambda s: (min((b.start_time for b in s.blocks), default="99:99"), s.id)
            )
            kept.update((s.id, s) for s in first[: self._max_visits])
        self._kept = kept
        return kept

    async def _job(self, job_id: int) -> Job:
        if job_id not in self._jobs:
            self._jobs[job_id] = job_of(await self._mcp.call("simprouat_get_job", job_id=job_id))
        return self._jobs[job_id]

    async def _timeline(self, job_id: int) -> list[dict[str, Any]]:
        if job_id not in self._timelines:
            self._timelines[job_id] = await self._pages("simprouat_get_job_timeline", "events", job_id=job_id)
        return self._timelines[job_id]

    async def _started_visits(self) -> list[Schedule]:
        """The kept visits up to today: the only ones that can have progress by now."""
        today = self._now().date()
        return [s for s in (await self._kept_visits()).values() if s.date <= today]

    def _visible(self, events: list[dict[str, Any]]) -> list[dict[str, Any]]:
        now = self._now()
        return [
            e for e in events if isinstance(e.get("date"), str) and datetime.fromisoformat(e["date"]) <= now
        ]

    # schedules

    async def list_schedules(self, date_from: date, date_to: date) -> list[Schedule]:
        if date_to < self._first_day or date_from > self._last_day:
            return []
        found = [s for s in (await self._kept_visits()).values() if date_from <= s.date <= date_to]
        return sorted(found, key=lambda s: (s.date, s.id))

    async def get_schedule(self, schedule_id: int) -> Schedule | None:
        return (await self._kept_visits()).get(schedule_id)

    # jobs and sites

    async def list_jobs(self) -> list[Job]:
        today = self._now().date()
        job_ids = sorted({s.job_id for s in (await self._kept_visits()).values()})
        jobs = [await self._job(job_id) for job_id in job_ids]
        return [j for j in jobs if j.date_issued is None or j.date_issued <= today]

    async def get_job(self, job_id: int) -> Job | None:
        return await self._job(job_id)

    async def get_site(self, site_id: int) -> Site | None:
        if site_id not in self._sites:
            self._sites[site_id] = site_of(await self._mcp.call("simprouat_get_site", site_id=site_id))
        return self._sites[site_id]

    # the technician's progress

    async def list_mobile_status(self, since: datetime) -> list[MobileStatusLog]:
        now = self._now()
        by_job: dict[int, list[Schedule]] = defaultdict(list)
        for schedule in await self._started_visits():
            by_job[schedule.job_id].append(schedule)
        found: list[MobileStatusLog] = []
        for job_id in sorted(by_job):
            found += statuses_of(await self._timeline(job_id), by_job[job_id])
        seen = [s for s in found if since <= s.date_synced <= now]
        return sorted(seen, key=lambda s: (s.date_synced, s.id))

    async def get_work_order(self, schedule: Schedule) -> WorkOrder | None:
        kept = (await self._kept_visits()).get(schedule.id)
        if kept is None or kept.date > self._now().date():
            return None
        events = self._visible(await self._timeline(kept.job_id))
        order = work_order_of(events, kept)
        if order is None:
            return None
        complete = work_order_of(await self._timeline(kept.job_id), kept)
        if complete is not None and complete.date_modified > self._now():
            return order.model_copy(update={"description_notes": ""})
        return order

    async def list_attachments(self, work_order_id: int) -> list[Attachment]:
        return []  # photos are not read in this version

    async def get_photo(self, work_order_id: int, attachment_id: str) -> bytes | None:
        return None

    async def get_signatures(self, work_order_id: int) -> MobileSignatures | None:
        kept = (await self._kept_visits()).get(work_order_id)  # the work order's id is the schedule's id
        if kept is None or kept.date > self._now().date():
            return None
        signed = signatures_of(await self._timeline(kept.job_id), kept)
        if signed is None or signed[1] > self._now():
            return None
        return signed[0]

    async def list_activity_schedules(self, staff_id: int, day: date) -> list[ActivitySchedule]:
        return []  # a UAT activity schedule carries no activity name, so leave and sickness are not read

    async def list_employees(self) -> list[Employee]:
        return []  # the server offers no employees list among the allowed reads


class UatForms:
    """Redadair Forms is not connected in a replay: no visit has a test form."""

    async def get_test_form(self, job_id: int, visit_date: date) -> TestForm | None:
        return None
