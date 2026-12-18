"""Records of the Simpro API that Redmen Ops reads, with Simpro's own field names as aliases.

Field names and value lists follow docs/simpro-structures.md. Only the fields the code reads are modelled; the
rest of a record is ignored and never held (the site's private notes, prices, banking, custom fields ...). The
top-level fields of each record read through a route are exactly the `columns` that route may fetch
(`gateways/read_only.py`). Attributes are snake_case, and a record can be built from Simpro names or ours.
"""

from __future__ import annotations

import datetime as dt
from typing import Annotated, Any

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field

from redmen_ops.clock import SYDNEY


def _name_of(value: Any) -> Any:
    """Simpro nests a name in a small record ({"ID": 2, "Name": "Travelling"}); keep the name."""
    return value.get("Name") if isinstance(value, dict) else value


NameOf = Annotated[str, BeforeValidator(_name_of)]


class _Record(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="ignore", frozen=True)


class StaffRef(_Record):
    id: int = Field(alias="ID")
    name: str = Field(alias="Name")
    type: str | None = Field(default=None, alias="Type")  # employee | contractor | plant


class Block(_Record):
    start_time: str = Field(alias="StartTime")
    end_time: str = Field(alias="EndTime")
    iso_start: dt.datetime = Field(alias="ISO8601StartTime")
    iso_end: dt.datetime = Field(alias="ISO8601EndTime")
    hrs: float = Field(alias="Hrs")


class Schedule(_Record):
    """One technician on one day (a booked visit). `Reference` is "<job id>-<cost center id>"."""

    id: int = Field(alias="ID")
    type: str = Field(alias="Type")  # lead | quote | job | activity
    reference: str = Field(alias="Reference")
    staff: StaffRef = Field(alias="Staff")
    date: dt.date = Field(alias="Date")
    blocks: list[Block] = Field(default_factory=list, alias="Blocks")
    date_modified: dt.datetime = Field(alias="DateModified")

    @property
    def job_id(self) -> int:
        return int(self.reference.split("-")[0])

    @property
    def cost_center_id(self) -> int:
        return int(self.reference.split("-")[1])


class Contact(_Record):
    """A job's site or customer contact. The email is read only to know whether one is on file, and it is
    blanked when the visit is built; the phone number is never modelled."""

    id: int = Field(alias="ID")
    given_name: str = Field(default="", alias="GivenName")
    family_name: str = Field(default="", alias="FamilyName")
    email: str = Field(default="", alias="Email")  # empty means no email on file


class SiteRef(_Record):
    id: int = Field(alias="ID")
    name: str = Field(alias="Name")


class CustomerRef(_Record):
    """The number of the client only: the name is not kept."""

    id: int = Field(alias="ID")


class Tag(_Record):
    id: int = Field(alias="ID")
    name: str = Field(alias="Name")


class Job(_Record):
    """The job a visit belongs to. Its internal notes (`Notes`), prices and custom fields are not read.

    The description (the attendance template staff fill in) is read for a call request,
    and the stage for whether the job is waiting for a technician."""

    id: int = Field(alias="ID")
    name: str = Field(alias="Name")
    customer: CustomerRef | None = Field(default=None, alias="Customer")
    customer_contact: Contact | None = Field(default=None, alias="CustomerContact")
    site: SiteRef = Field(alias="Site")
    site_contact: Contact | None = Field(default=None, alias="SiteContact")
    tags: list[Tag] = Field(default_factory=list, alias="Tags")
    date_issued: dt.date | None = Field(default=None, alias="DateIssued")
    due_date: dt.date | None = Field(default=None, alias="DueDate")
    description: str = Field(default="", alias="Description")  # HTML
    stage: str = Field(default="", alias="Stage")  # Pending | Progress | Complete | Invoiced | Archived


class Site(_Record):
    """The site of a job. Only the public notes are read; the private notes are never fetched nor held."""

    id: int = Field(alias="ID")
    name: str = Field(alias="Name")
    public_notes: str = Field(default="", alias="PublicNotes")  # HTML


class StaffContact(_Record):
    email: str = Field(default="", alias="Email")
    cell_phone: str = Field(default="", alias="CellPhone")
    preferred_notification_method: str = Field(default="Email", alias="PreferredNotificationMethod")


class StaffMember(_Record):
    """An employee (`/employees/{id}`) or a contractor (`/contractors/{id}`): the same shape for our use."""

    id: int = Field(alias="ID")
    name: str = Field(alias="Name")
    position: str = Field(default="", alias="Position")
    primary_contact: StaffContact | None = Field(default=None, alias="PrimaryContact")
    archived: bool = Field(default=False, alias="Archived")


class Employee(_Record):
    """One row of the employees list (`/employees/`), as the Scheduling crew reads it: who may be proposed.

    No contact details: the list is read with these four columns only."""

    id: int = Field(alias="ID")
    name: str = Field(alias="Name")
    position: str = Field(default="", alias="Position")
    archived: bool = Field(default=False, alias="Archived")


class WorkOrderRef(_Record):
    id: int = Field(alias="ID")
    project_id: int = Field(alias="ProjectID")
    cost_center_id: int = Field(alias="CostCenterID")


class MobileStatusLog(_Record):
    """One press of Travelling, Onsite or Completed in the Simpro app.

    `date_logged` is when the technician pressed it, `date_synced` when Simpro received it."""

    id: int = Field(alias="ID")
    staff: StaffRef = Field(alias="Staff")
    work_order: WorkOrderRef = Field(alias="WorkOrder")
    status_name: NameOf = Field(alias="Status")
    date_logged: dt.datetime = Field(alias="DateLogged")
    date_synced: dt.datetime = Field(alias="DateSynced")


def status_belongs_to(status: MobileStatusLog, schedule: Schedule) -> bool:
    """Whether a status press belongs to this booked visit: same job and cost center, same technician, and
    pressed on the visit's day (Sydney time). The one rule for it, used by event detection and the visit."""
    ref = status.work_order
    return (
        ref.project_id == schedule.job_id
        and ref.cost_center_id == schedule.cost_center_id
        and status.staff.id == schedule.staff.id
        and status.date_logged.astimezone(SYDNEY).date() == schedule.date
    )


class WorkOrder(_Record):
    """One technician's piece of work on one day. `description_notes` is the technician's work note (HTML).
    The test results come from the Redadair test form, not from the work order's assets."""

    id: int = Field(alias="ID")
    staff: StaffRef = Field(alias="Staff")
    work_order_date: dt.date = Field(alias="WorkOrderDate")
    description_notes: str = Field(default="", alias="DescriptionNotes")
    description_notes_customer_visible: bool = Field(default=False, alias="DescriptionNotesCustomerVisible")
    date_modified: dt.datetime = Field(alias="DateModified")


class Attachment(_Record):
    id: str = Field(alias="ID")
    filename: str = Field(alias="Filename")
    date_added: dt.datetime = Field(alias="DateAdded")


class MobileSignatures(_Record):
    technician: str = Field(default="", alias="Technician")
    client: str = Field(default="", alias="Client")


class ActivitySchedule(_Record):
    """Leave, sickness and other absence: a schedule that books a person for an activity, not a job."""

    id: int = Field(alias="ID")
    staff: StaffRef = Field(alias="Staff")
    date: dt.date = Field(alias="Date")
    activity_name: NameOf = Field(alias="Activity")


class TimelineEntry(_Record):
    type: str = Field(alias="Type")  # System | Schedule | Mobile Status | Work Note | Signature
    message: str = Field(alias="Message")
    staff: StaffRef = Field(alias="Staff")
    date: dt.date = Field(alias="Date")


class ScheduleLog(_Record):
    """One line of the schedule log (`/logs/schedules/`): who changed a booking and what they did."""

    id: int = Field(alias="ID")
    schedule_id: int = Field(alias="ScheduleID")
    message: str = Field(alias="Message")
    staff: StaffRef = Field(alias="Staff")
    date_logged: dt.datetime = Field(alias="DateLogged")
