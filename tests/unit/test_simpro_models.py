from datetime import date, datetime

import pytest
from pydantic import ValidationError
from spec_examples import is_, spec_example

from redmen_ops.domain.forms_models import TestForm, TestItem
from redmen_ops.domain.simpro_models import (
    ActivitySchedule,
    Attachment,
    Employee,
    Job,
    MobileSignatures,
    MobileStatusLog,
    Schedule,
    Site,
    StaffMember,
    TimelineEntry,
    WorkOrder,
)

SCHEDULE_EXAMPLE = spec_example(is_("ID", 48213))


def test_schedule_parses_the_example_in_the_spec() -> None:
    s = Schedule.model_validate(SCHEDULE_EXAMPLE)
    assert (s.id, s.staff.name, s.date, s.job_id, s.cost_center_id) == (
        48213,
        "Daniel Reyes",
        date(2026, 12, 28),
        20417,
        31562,
    )
    assert s.blocks[0].start_time == "09:00"
    assert s.blocks[0].iso_start == datetime.fromisoformat("2026-12-28T09:00:00+11:00")
    assert s.date_modified.utcoffset() is not None


def test_every_spec_example_parses() -> None:
    job = Job.model_validate(spec_example(is_("Type", "Service")))
    assert job.id == 20417 and job.name == "Monthly fire detection and sprinkler test"
    assert job.site.id == 3391 and job.site_contact is not None and job.site_contact.id == 1277
    assert [t.name for t in job.tags] == ["AS1851"]
    assert job.site_contact.email.endswith(".example")
    assert not hasattr(job, "notes") and not hasattr(job.site_contact, "cell_phone")

    site_record = spec_example(lambda b: isinstance(b, dict) and "PublicNotes" in b)
    site = Site.model_validate({**site_record, "PrivateNotes": "<p>alarm code 4321</p>"})
    assert site.id == 3391 and site.public_notes
    assert not hasattr(site, "private_notes") and "4321" not in repr(site)

    staff = StaffMember.model_validate(
        spec_example(lambda b: isinstance(b, dict) and "Zones" in b and "Position" in b)
    )
    assert staff.id == 27 and staff.primary_contact is not None

    activity = ActivitySchedule.model_validate(
        spec_example(lambda b: isinstance(b, dict) and "Activity" in b)
    )
    assert activity.activity_name == "Annual Leave" and activity.date == date(2026, 12, 29)

    status = MobileStatusLog.model_validate(spec_example(lambda b: isinstance(b, dict) and "DateSynced" in b))
    assert status.status_name == "Travelling" and status.work_order.id == 66120
    assert status.work_order.project_id == 20417 and status.work_order.cost_center_id == 31562
    assert status.date_synced > status.date_logged

    timeline = spec_example(lambda b: isinstance(b, list) and b and "Message" in b[0])
    entries = [TimelineEntry.model_validate(e) for e in timeline]
    assert entries[0].type == "Mobile Status" and entries[-1].date == date(2026, 11, 20)

    order = WorkOrder.model_validate(spec_example(lambda b: isinstance(b, dict) and "DescriptionNotes" in b))
    assert order.id == 66120 and order.description_notes_customer_visible is True
    assert order.description_notes

    attachment = Attachment.model_validate(spec_example(lambda b: isinstance(b, dict) and "MimeType" in b))
    assert attachment.filename == "zone3-detector-replaced.jpg"
    assert attachment.date_added.utcoffset() is not None

    signatures = spec_example(lambda b: isinstance(b, list) and b and "Client" in b[0])
    assert MobileSignatures.model_validate(signatures[0]).client == "<signature image data>"


def test_unknown_fields_are_ignored_and_models_are_frozen() -> None:
    s = Schedule.model_validate({**SCHEDULE_EXAMPLE, "SomethingNew": 1})
    assert not hasattr(s, "SomethingNew")
    with pytest.raises(ValidationError):
        s.id = 1  # type: ignore[misc]


def test_models_accept_python_names_too() -> None:
    item = TestItem(
        asset_name="Sprinkler System",
        location="Level 2 riser",
        service_level="Monthly",
        result="Pass",
        notes="",
    )
    assert TestForm(
        job_id=20417,
        visit_date=date(2026, 12, 28),
        technician_name="Daniel Reyes",
        standard="AS 1851",
        items=[item],
    ).items == [item]


def test_an_unknown_test_result_is_refused() -> None:
    with pytest.raises(ValidationError):
        TestItem(asset_name="x", location="y", service_level="Monthly", result="Maybe", notes="")  # type: ignore[arg-type]


def test_a_job_keeps_its_description_and_stage() -> None:
    site = {"ID": 2, "Name": "y"}
    job = Job.model_validate(
        {"ID": 1, "Name": "x", "Site": site, "Description": "<p>x</p>", "Stage": "Pending"}
    )
    assert job.description == "<p>x</p>" and job.stage == "Pending"
    plain = Job.model_validate({"ID": 1, "Name": "x", "Site": site})
    assert plain.description == "" and plain.stage == ""


def test_an_employee_holds_only_what_the_scheduling_crew_reads() -> None:
    record = {
        "ID": 27,
        "Name": "Daniel Reyes",
        "Position": "Fire Technician",
        "Archived": False,
        "PrimaryContact": {"Email": "x@y.example", "CellPhone": "0400 000 000"},
    }
    employee = Employee.model_validate(record)
    assert (employee.id, employee.name, employee.position, employee.archived) == (
        27,
        "Daniel Reyes",
        "Fire Technician",
        False,
    )
    assert not hasattr(employee, "primary_contact") and "0400" not in repr(employee)
