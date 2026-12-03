"""Records of the Simpro API that Redmen Ops reads, with Simpro's own field names as aliases.

Field names and value lists follow docs/simpro-structures.md. Only the fields we use are modelled; the rest
of a record is ignored. Attributes are snake_case, and a record can be built from Simpro names or ours.
"""

from __future__ import annotations

import datetime as dt
from typing import Annotated, Any, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, model_validator


def _name_of(value: Any) -> Any:
    """Simpro nests a name in a small record ({"ID": 2, "Name": "Travelling"}); keep the name."""
    return value.get("Name") if isinstance(value, dict) else value


def _on_stop_of(value: Any) -> Any:
    return value.get("OnStop") if isinstance(value, dict) else value


NameOf = Annotated[str, BeforeValidator(_name_of)]


class _Record(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="ignore", frozen=True)


class StaffRef(_Record):
    id: int = Field(alias="ID")
    name: str = Field(alias="Name")
    type: str | None = Field(default=None, alias="Type")  # employee | contractor | plant
    type_id: int | None = Field(default=None, alias="TypeId")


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
    total_hours: float = Field(alias="TotalHours")
    notes: str = Field(default="", alias="Notes")
    is_locked: bool = Field(default=False, alias="IsLocked")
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
    id: int = Field(alias="ID")
    given_name: str = Field(default="", alias="GivenName")
    family_name: str = Field(default="", alias="FamilyName")
    email: str = Field(default="", alias="Email")  # empty means no email on file
    cell_phone: str = Field(default="", alias="CellPhone")


class CustomerRef(_Record):
    id: int = Field(alias="ID")
    type: str = Field(default="Company", alias="Type")
    company_name: str = Field(default="", alias="CompanyName")
    given_name: str = Field(default="", alias="GivenName")
    family_name: str = Field(default="", alias="FamilyName")


class SiteRef(_Record):
    id: int = Field(alias="ID")
    name: str = Field(alias="Name")


class Tag(_Record):
    id: int = Field(alias="ID")
    name: str = Field(alias="Name")


class JobStatus(_Record):
    id: int = Field(alias="ID")
    name: str = Field(alias="Name")
    color: str = Field(default="", alias="Color")


class CustomFieldDefinition(_Record):
    id: int = Field(alias="ID")
    name: str = Field(alias="Name")
    type: str = Field(alias="Type")  # List | Text | Date | Numeric | Hyperlink
    list_items: list[str] = Field(default_factory=list, alias="ListItems")


class CustomFieldValue(_Record):
    custom_field: CustomFieldDefinition = Field(alias="CustomField")
    value: str | None = Field(default=None, alias="Value")


class Job(_Record):
    id: int = Field(alias="ID")
    type: str = Field(alias="Type")  # Project | Service | Prepaid
    name: str = Field(alias="Name")
    description: str = Field(default="", alias="Description")  # HTML
    notes: str = Field(default="", alias="Notes")  # HTML
    customer: CustomerRef = Field(alias="Customer")
    customer_contact: Contact | None = Field(default=None, alias="CustomerContact")
    site: SiteRef = Field(alias="Site")
    site_contact: Contact | None = Field(default=None, alias="SiteContact")
    tags: list[Tag] = Field(default_factory=list, alias="Tags")
    technicians: list[StaffRef] = Field(default_factory=list, alias="Technicians")
    stage: str = Field(alias="Stage")  # Pending | Progress | Complete | Invoiced | Archived
    status: JobStatus = Field(alias="Status")
    custom_fields: list[CustomFieldValue] = Field(default_factory=list, alias="CustomFields")
    date_modified: dt.datetime = Field(alias="DateModified")


class Address(_Record):
    address: str = Field(default="", alias="Address")
    city: str = Field(default="", alias="City")
    state: str = Field(default="", alias="State")
    postal_code: str = Field(default="", alias="PostalCode")
    country: str = Field(default="", alias="Country")


class SitePrimaryContact(_Record):
    contact: Contact = Field(alias="Contact")
    preferred_notification_method: str = Field(default="Email", alias="PreferredNotificationMethod")


class Site(_Record):
    id: int = Field(alias="ID")
    name: str = Field(alias="Name")
    address: Address = Field(alias="Address")
    primary_contact: SitePrimaryContact | None = Field(default=None, alias="PrimaryContact")
    public_notes: str = Field(default="", alias="PublicNotes")  # HTML
    private_notes: str = Field(default="", alias="PrivateNotes")  # HTML
    archived: bool = Field(default=False, alias="Archived")


class Customer(_Record):
    id: int = Field(alias="ID")
    company_name: str = Field(default="", alias="CompanyName")
    banking_on_stop: Annotated[bool, BeforeValidator(_on_stop_of)] = Field(alias="Banking")
    archived: bool = Field(default=False, alias="Archived")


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


class WorkOrderRef(_Record):
    id: int = Field(alias="ID")
    type: str = Field(alias="Type")  # Job | Quote
    project_id: int = Field(alias="ProjectID")
    cost_center_id: int = Field(alias="CostCenterID")
    href: str = Field(alias="_href")


class MobileStatusLog(_Record):
    """One press of Travelling, Onsite or Completed in the Simpro app.

    `date_logged` is when the technician pressed it, `date_synced` when Simpro received it."""

    id: int = Field(alias="ID")
    staff: StaffRef = Field(alias="Staff")
    work_order: WorkOrderRef = Field(alias="WorkOrder")
    status_name: NameOf = Field(alias="Status")
    date_logged: dt.datetime = Field(alias="DateLogged")
    date_synced: dt.datetime = Field(alias="DateSynced")


class WorkOrderAsset(_Record):
    asset_id: int = Field(alias="AssetID")
    asset_type_name: str = Field(alias="AssetTypeName")
    result: Literal["NoTest", "Fail", "Pass"] = Field(alias="Result")

    @model_validator(mode="before")
    @classmethod
    def _flatten(cls, data: Any) -> Any:
        """Simpro nests the asset: {"Asset": {"ID": 77120, "AssetType": {"Name": ...}}, "Result": ...}."""
        if isinstance(data, dict) and "Asset" in data:
            asset = data["Asset"]
            return {
                "AssetID": asset["ID"],
                "AssetTypeName": asset["AssetType"]["Name"],
                "Result": data["Result"],
            }
        return data


class WorkOrder(_Record):
    """One technician's piece of work on one day. `description_notes` is the technician's work note (HTML)."""

    id: int = Field(alias="ID")
    staff: StaffRef = Field(alias="Staff")
    work_order_date: dt.date = Field(alias="WorkOrderDate")
    description_notes: str = Field(default="", alias="DescriptionNotes")
    description_notes_customer_visible: bool = Field(default=False, alias="DescriptionNotesCustomerVisible")
    approved: bool = Field(default=False, alias="Approved")
    blocks: list[Block] = Field(default_factory=list, alias="Blocks")
    work_order_assets: list[WorkOrderAsset] = Field(default_factory=list, alias="WorkOrderAssets")
    date_modified: dt.datetime = Field(alias="DateModified")


class Attachment(_Record):
    id: str = Field(alias="ID")
    filename: str = Field(alias="Filename")
    mime_type: str = Field(alias="MimeType")
    file_size_bytes: int = Field(alias="FileSizeBytes")
    date_added: dt.datetime = Field(alias="DateAdded")
    added_by: StaffRef = Field(alias="AddedBy")


class MobileSignatures(_Record):
    technician: str = Field(default="", alias="Technician")
    client: str = Field(default="", alias="Client")


class ActivitySchedule(_Record):
    """Leave, sickness and other absence: a schedule that books a person for an activity, not a job."""

    id: int = Field(alias="ID")
    staff: StaffRef = Field(alias="Staff")
    date: dt.date = Field(alias="Date")
    total_hours: float = Field(alias="TotalHours")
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
