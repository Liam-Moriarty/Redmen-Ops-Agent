"""Turns the Simpro UAT server's records into the Simpro models the crews already use. Pure: no I/O.

What is kept is only what the models hold. Free text from UAT (a job's description, a site's public notes, the
technician's notes) has its contact details removed here, before anything else sees it: UAT clients are real.
A UAT job has no contact on record (the server gives none), so `site_contact` and `customer_contact` are None.

The server gives no work order, no mobile status log and no signature record. They are rebuilt from the job's
timeline, for one booked visit (one schedule: one technician, one job, one day):
- a status: each "Mobile status set to X (HH:MM)" in a "Mobile Status" entry by that technician on that day;
- the work order: its id is the schedule's id; its note is the "Work Order Description" entries, then the
  "Work Order Technician Notes" entries, by that technician on that day;
- the signatures: "Technician signature captured" and "Customer signature captured" in "Mobile Signature"
  entries by that technician on that day.
"""

from __future__ import annotations

import html
import re
import zlib
from datetime import date, datetime, time
from typing import Any

from redmen_ops.clock import SYDNEY
from redmen_ops.domain.simpro_models import (
    Job,
    MobileSignatures,
    MobileStatusLog,
    Schedule,
    Site,
    WorkOrder,
)
from redmen_ops.guardrails.redact import redact

_STATUS = re.compile(r"Mobile status set to (?P<name>[A-Za-z ]+?) \((?P<hh>\d{1,2}):(?P<mm>\d{2})\)")
_SIGNED = re.compile(r"(?P<who>Technician|Customer) signature captured")
_NOTE_TYPES = ("Work Order Description", "Work Order Technician Notes")


def _staff(record: Any) -> dict[str, Any]:
    """The server gives no staff type: a person booked on a job schedule counts as an employee (Redmen's
    stand-ins are still told apart by name, in `watch/events.py`)."""
    return {"ID": int(record["id"]), "Name": str(record.get("name") or ""), "Type": "employee"}


def _when(text: str) -> datetime:
    found = datetime.fromisoformat(text)
    if found.tzinfo is None:
        found = found.replace(tzinfo=SYDNEY)
    return found.astimezone(SYDNEY)


def _hhmm(text: str) -> str:
    return _when(text).strftime("%H:%M")


def schedule_of(record: dict[str, Any]) -> Schedule:
    day = date.fromisoformat(record["date"])
    blocks = [
        {
            "StartTime": _hhmm(b["start"]),
            "EndTime": _hhmm(b["end"]),
            "ISO8601StartTime": _when(b["start"]),
            "ISO8601EndTime": _when(b["end"]),
            "Hrs": float(b.get("hours") or 0),
        }
        for b in record.get("blocks") or []
    ]
    return Schedule.model_validate(
        {
            "ID": int(record["id"]),
            "Type": str(record["type"]),
            "Reference": str(record["reference"]),
            "Staff": _staff(record["staff"]),
            "Date": day,
            "Blocks": blocks,
            # the server gives no modified time: midnight of the visit day stands in
            "DateModified": datetime.combine(day, time(0, 0), tzinfo=SYDNEY),
        }
    )


def _day(text: Any) -> date | None:
    return date.fromisoformat(str(text)[:10]) if text else None


def job_of(record: dict[str, Any]) -> Job:
    """The job, without contacts, money, internal notes or tags; free text has its contact details removed."""
    site = record.get("site") or {}
    customer = (record.get("customer") or {}).get("id")
    return Job.model_validate(
        {
            "ID": int(record["id"]),
            "Name": redact(str(record.get("name") or "")),
            "Site": {"ID": int(site.get("id") or 0), "Name": redact(str(site.get("name") or ""))},
            "SiteContact": None,
            "Customer": {"ID": int(customer)} if customer else None,  # the number only, never the name
            "CustomerContact": None,
            "Tags": [],
            "DateIssued": _day(record.get("date_issued")),
            "DueDate": _day(record.get("due_date")),
            "Description": redact(str(record.get("description") or "")),
            "Stage": str(record.get("stage") or ""),
        }
    )


def site_of(record: dict[str, Any]) -> Site:
    """The site's name and public notes only; the address is not kept."""
    return Site.model_validate(
        {
            "ID": int(record["id"]),
            "Name": redact(str(record.get("name") or "")),
            "PublicNotes": redact(str(record.get("public_notes") or "")),
        }
    )


def _by(event: dict[str, Any], schedule: Schedule) -> bool:
    """Whether a timeline entry was made by this visit's technician on this visit's day (Sydney)."""
    staff = event.get("staff") or {}
    when = event.get("date")
    if not isinstance(when, str) or staff.get("id") != schedule.staff.id:
        return False
    return _when(when).date() == schedule.date


def _first_start(schedule: Schedule) -> str:
    return min((b.start_time for b in schedule.blocks), default="99:99")


def _status_id(schedule_id: int, name: str, hhmm: str) -> int:
    """The same press always gets the same id (a positive 31-bit number)."""
    return zlib.crc32(f"{schedule_id}|{name}|{hhmm}".encode()) & 0x7FFFFFFF


def statuses_of(events: list[dict[str, Any]], schedules: list[Schedule]) -> list[MobileStatusLog]:
    """The status presses in one job's timeline, each tied to the job's visit of that technician and day.

    When one technician has two visits of the job on one day, a press goes to the earlier one."""
    found: dict[int, MobileStatusLog] = {}
    ordered = sorted(schedules, key=lambda s: (_first_start(s), s.id))
    for event in events:
        if event.get("type") != "Mobile Status":
            continue
        schedule = next((s for s in ordered if _by(event, s)), None)
        if schedule is None:
            continue
        synced = _when(event["date"])
        for match in _STATUS.finditer(str(event.get("message") or "")):
            hour, minute = int(match["hh"]), int(match["mm"])
            if hour > 23 or minute > 59:
                continue
            name = match["name"].strip()
            status_id = _status_id(schedule.id, name, f"{hour:02d}:{minute:02d}")
            found[status_id] = MobileStatusLog.model_validate(
                {
                    "ID": status_id,
                    "Staff": schedule.staff,
                    "WorkOrder": {
                        "ID": schedule.id,
                        "ProjectID": schedule.job_id,
                        "CostCenterID": schedule.cost_center_id,
                    },
                    "Status": name,
                    "DateLogged": datetime.combine(synced.date(), time(hour, minute), tzinfo=SYDNEY),
                    "DateSynced": synced,
                }
            )
    return sorted(found.values(), key=lambda s: (s.date_synced, s.date_logged, s.id))


def work_order_of(events: list[dict[str, Any]], schedule: Schedule) -> WorkOrder | None:
    """The visit's work order: None with no note and no status; with statuses only, an empty note."""
    notes = sorted(
        (e for e in events if e.get("type") in _NOTE_TYPES and _by(e, schedule)),
        key=lambda e: (_NOTE_TYPES.index(e["type"]), _when(e["date"])),
    )
    statuses = statuses_of(events, [schedule])
    if not notes and not statuses:
        return None
    if notes:
        text = "\n\n".join(html.escape(redact(str(e.get("message") or "")), quote=False) for e in notes)
        modified = max(_when(e["date"]) for e in notes)
    else:
        text = ""
        modified = min(s.date_logged for s in statuses)
    return WorkOrder.model_validate(
        {
            "ID": schedule.id,
            "Staff": schedule.staff,
            "WorkOrderDate": schedule.date,
            "DescriptionNotes": text,
            "DescriptionNotesCustomerVisible": False,
            "DateModified": modified,
        }
    )


def signatures_of(
    events: list[dict[str, Any]], schedule: Schedule
) -> tuple[MobileSignatures, datetime] | None:
    """The visit's signatures and when the last one was captured, or None if nobody signed."""
    technician = client = ""
    last: datetime | None = None
    for event in events:
        if event.get("type") != "Mobile Signature" or not _by(event, schedule):
            continue
        for match in _SIGNED.finditer(str(event.get("message") or "")):
            if match["who"] == "Technician":
                technician = "captured"
            else:
                client = "captured"
            when = _when(event["date"])
            last = when if last is None or when > last else last
    if last is None:
        return None
    return MobileSignatures.model_validate({"Technician": technician, "Client": client}), last
