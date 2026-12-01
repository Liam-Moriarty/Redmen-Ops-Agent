# Simpro record structures for site visits and service reports

Taken on 1 Dec 2026 from the Simpro developer documentation (`https://developer.simprogroup.com/apidoc/`) and its
Swagger / OpenAPI 2.0 specification (`https://developer.simprogroup.com/apidoc/swagger.zip`, "Simpro Rest API" v1.0,
737 routes). Field names and value lists below are copied from that specification. The example values are ours.

Only the parts we need are listed. Every record has more fields (mostly money) that we leave out.

## How the API works (the parts that shape our records)
- Every route starts with `/api/v1.0/companies/{companyID}/`. A single-company build uses `0`. Redmen's build has
  several companies (1 = Red Men Fire Protection, see `redadair-notes.md`), so the company ID is part of every record.
- Lists return 30 rows by default, 250 at most (`pageSize`, `page`). The headers `Result-Total`, `Result-Pages` and
  `Result-Count` say how many there are.
- `columns=ID,Date,Staff` picks the fields. A list without `columns` returns only a few fields (a job list returns
  only `ID`, `Description`, `Total`), so we always ask for the columns we need.
- Filters go in the query string by field name, with the operators `lt()`, `le()`, `gt()`, `ge()`, `ne()`,
  `between()`, `in()`, `!in()`. Example: `JobID=in(1,2)`, `Field=ne(null)`. The specification only spells the
  operators out for some fields; filtering schedules by `Date` must be tried on the real build.
- `orderby=-Date` sorts (a minus sign means newest first). `display=all` on a job returns its sections and cost centers.
- `If-Modified-Since` / `If-Modified-Before` headers return only the records changed in that time.
- Dates are `YYYY-MM-DD`, times `HH:MM`, date-times RFC 3339 (`2026-12-28T09:00:00+11:00`).
- `Description` and `Notes` fields hold HTML.
- Errors come back as `{"errors": [{"path": "/Field", "message": "...", "value": ...}]}`.
- Sign-in is OAuth2. Not looked at yet: the grant types and the call limits pages.

## Records for the visit notice (Row 75)

### 1. Schedule: the booked visit
The booking lives on the **schedule**, not on the job. One schedule = one technician on one day.

`GET /schedules/` (filters: `JobID`, plus field filters) and `GET /schedules/{scheduleID}`

```json
{
  "ID": 48213,
  "Type": "job",
  "Reference": "20417-31562",
  "Project": "20417, 18834, 31562",
  "TotalHours": 1.5,
  "Notes": "",
  "IsLocked": false,
  "Staff": { "ID": 27, "Name": "Daniel Reyes", "Type": "employee", "TypeId": 27 },
  "Date": "2026-12-28",
  "Blocks": [
    {
      "Hrs": 1.5,
      "StartTime": "09:00",
      "ISO8601StartTime": "2026-12-28T09:00:00+11:00",
      "EndTime": "10:30",
      "ISO8601EndTime": "2026-12-28T10:30:00+11:00",
      "ScheduleRate": { "ID": 1, "Name": "Normal Time" }
    }
  ],
  "DateModified": "2026-11-27T14:12:05+11:00"
}
```
- `Type`: `lead | quote | job | activity`. We only read `job`.
- `Reference`: job ID and cost center ID. `Project`: job ID, section ID, cost center ID.
- `Staff.Type`: `employee | contractor | plant`. A contractor here means a subcontractor attends.
- The exact text format of `Reference` and `Project` must be checked on the real build.

Moving a visit is a change to the schedule under its cost center:
`PATCH /jobs/{jobID}/sections/{sectionID}/costCenters/{costCenterID}/schedules/{scheduleID}` with

```json
{ "Staff": 27, "Date": "2027-01-11", "Blocks": [ { "StartTime": "09:00", "EndTime": "10:30", "ScheduleRate": 1 } ] }
```
(`POST` on the same list creates one, `DELETE` removes one.) Phase 1 writes nothing to Simpro; this is for later.

### 2. Job: what the visit is for, and who to tell
`GET /jobs/{jobID}`

```json
{
  "ID": 20417,
  "Type": "Service",
  "Name": "Monthly fire detection and sprinkler test",
  "Description": "<p>Monthly AS 1851 routine service.</p>",
  "Notes": "",
  "Customer": { "ID": 518, "Type": "Company", "CompanyName": "Harbour Street Dental Pty Ltd", "GivenName": "", "FamilyName": "" },
  "CustomerContract": { "ID": 61, "Name": "Fire services 2026", "StartDate": "2026-01-01", "EndDate": "2026-12-31", "ContractNo": "C-0061" },
  "CustomerContact": { "ID": 903, "GivenName": "Priya", "FamilyName": "Nair", "Email": "priya.nair@harbourstreetdental.example", "CellPhone": "0400 555 014" },
  "AdditionalContacts": [],
  "Site": { "ID": 3391, "Name": "Harbour Street Dental - Level 2, 14 Harbour St" },
  "SiteContact": { "ID": 1277, "GivenName": "Tom", "FamilyName": "Whelan", "Email": "tom.whelan@harbourstreetdental.example", "CellPhone": "0400 555 027" },
  "OrderNo": "",
  "DateIssued": "2026-11-20",
  "DueDate": "2026-12-31",
  "DueTime": null,
  "Tags": [ { "ID": 4, "Name": "AS1851" } ],
  "Technicians": [ { "ID": 27, "Name": "Daniel Reyes", "Type": "employee", "TypeId": 27 } ],
  "ProjectManager": { "ID": 12, "Name": "Marisol Tan", "Type": "employee", "TypeId": 12 },
  "Stage": "Pending",
  "Status": { "ID": 8, "Name": "Scheduled", "Color": "#3C78D8" },
  "ConvertedFrom": { "ID": 144, "Type": "Recurring", "Date": "2026-11-20T08:00:00+11:00" },
  "CustomFields": [
    { "CustomField": { "ID": 15, "Name": "Site visit notices", "Type": "List", "ListItems": ["Send", "Do not send"], "IsMandatory": false }, "Value": "Send" }
  ],
  "CompletedDate": null,
  "DateModified": "2026-11-27T14:12:05+11:00"
}
```
- `Type`: `Project | Service | Prepaid`. `Stage`: `Pending | Progress | Complete | Invoiced | Archived`.
- `Status` is the company's own status list (`GET /setup/statusCodes/projects/`): `ID`, `Name`, `Color`.
- `Tags` are the company's own project tags (`GET /setup/tags/projects/`).
- `ConvertedFrom.Type`: `Quote | Recurring | lead | Task`. A monthly test job normally comes from a recurring job.
- `CustomFields[].CustomField.Type`: `List | Text | Date | Numeric | Hyperlink`. The custom field shown above is our
  own example; Simpro has no built-in "no notices" field.
- The kind of job (monthly test, Lev 1, repair...) is not a field. At Redmen it shows as a placeholder technician
  name such as "A TESTING JOB" in `Technicians[].Name` before a real technician is assigned (see `redadair-notes.md`).
- Job notes are separate records: `GET/POST /jobs/{jobID}/notes/` with `Subject`, `Note` (HTML), `DateCreated`,
  `FollowUpDate`, `Visibility {Customer, Admin}`, `AssignTo`, `SubmittedBy`. A note is the natural place to record
  "notice sent" and "confirmed by ...".

### 3. Site and site contact: where, and who receives the notice
`GET /sites/{siteID}`

```json
{
  "ID": 3391,
  "Name": "Harbour Street Dental - Level 2, 14 Harbour St",
  "Address": { "Address": "Level 2, 14 Harbour Street", "City": "Sydney", "State": "NSW", "PostalCode": "2000", "Country": "Australia" },
  "PrimaryContact": {
    "Contact": { "ID": 1277, "GivenName": "Tom", "FamilyName": "Whelan", "Email": "tom.whelan@harbourstreetdental.example" },
    "PreferredNotificationMethod": "Email"
  },
  "PublicNotes": "<p>Report to reception on Level 2. Fire panel is in the ground floor lobby.</p>",
  "PrivateNotes": "<p>Lockbox code held by the office.</p>",
  "Zone": { "ID": 3, "Name": "Sydney CBD" },
  "PreferredTechnicians": [],
  "Customers": [ { "ID": 518, "Type": "Company", "CompanyName": "Harbour Street Dental Pty Ltd", "GivenName": "", "FamilyName": "" } ],
  "Archived": false,
  "CustomFields": [],
  "DateModified": "2026-08-03T10:20:00+10:00"
}
```
`GET /sites/{siteID}/contacts/{contactID}` (customer contacts have the same shape under
`/customers/{customerID}/contacts/{contactID}`, plus `JobContact`, `PrimaryJobContact` and similar yes/no flags):

```json
{
  "ID": 1277, "Title": "Mr", "GivenName": "Tom", "FamilyName": "Whelan",
  "Email": "tom.whelan@harbourstreetdental.example",
  "WorkPhone": "02 5550 0142", "CellPhone": "0400 555 027", "AltPhone": "",
  "Department": "", "Position": "Practice Manager", "Notes": "",
  "PrimaryContact": true, "CustomFields": [], "DateModified": "2026-08-03T10:20:00+10:00"
}
```
- An empty `Email` is how "no email on file" appears.
- Access instructions have no field of their own: they sit in the site's `PublicNotes` / `PrivateNotes` or in the job.

### 4. Customer: when no notice must go out
`GET /customers/companies/{customerID}` (individual customers: `/customers/individuals/{customerID}`)

```json
{
  "ID": 518, "Type": "Company", "CompanyName": "Harbour Street Dental Pty Ltd",
  "Email": "accounts@harbourstreetdental.example", "Phone": "02 5550 0140", "DoNotCall": false,
  "CustomerType": "Customer",
  "Tags": [ { "ID": 2, "Name": "Monthly testing" } ],
  "Profile": { "Notes": "", "CustomerGroup": { "ID": 1, "Name": "Commercial" }, "AccountManager": { "ID": 12, "Name": "Marisol Tan" } },
  "Banking": { "OnStop": false, "CreditLimit": 5000 },
  "Archived": false,
  "Sites": [ { "ID": 3391, "Name": "Harbour Street Dental - Level 2, 14 Harbour St" } ],
  "Contracts": [ { "ID": 61, "Name": "Fire services 2026", "StartDate": "2026-01-01", "EndDate": "2026-12-31", "ContractNo": "C-0061", "Expired": false } ],
  "Contacts": [ { "ID": 903, "GivenName": "Priya", "FamilyName": "Nair", "Email": "priya.nair@harbourstreetdental.example", "CellPhone": "0400 555 014" } ],
  "CustomFields": [],
  "DateModified": "2026-10-11T09:00:00+11:00"
}
```
| Our rule | Where it can be read in Simpro |
|---|---|
| Job on stop | `Banking.OnStop` on the customer (credit stop). Whether "CLIENT ON STOP / DO NOT SCHEDULE" is this flag or a text in the job must be asked. |
| Client is leaving | `Contracts[].EndDate` / `Expired`, or `Archived`. To confirm with Redmen. |
| Client asked for no notices | No built-in field. Needs a custom field (customer, site or job) or a customer tag. |
| Sales quote | It is a quote, not a job: quote schedules have `Type: "quote"`, so they never appear among job schedules. |

### 5. Technician
`GET /employees/{employeeID}` and `GET /contractors/{contractorID}` (the notice only needs the name)

```json
{
  "ID": 27, "Name": "Daniel Reyes", "Position": "Fire Technician",
  "PrimaryContact": { "Email": "daniel.reyes@redmen.example", "CellPhone": "0400 555 090", "PreferredNotificationMethod": "Email" },
  "Zones": [ { "ID": 3, "Name": "Sydney CBD" } ],
  "Archived": false
}
```
`PrimaryContact.PreferredNotificationMethod`: `EmailAndSMS | Email | SMS`.

### 6. Knowing when something changed
Two ways, both in the specification:
- **Webhooks** (`/setup/webhooks/`): Simpro calls our address when an event happens. Events we care about:
  `job.schedule.created`, `job.schedule.updated`, `job.schedule.deleted`, `job.created`, `job.updated`,
  `job.status`, `job.stage.complete`, `job.note.created`, `job.asset.tested`, `site.updated`, `contact.updated`,
  `company.customer.updated`, `customer.contract.updated`.

  ```json
  {
    "ID": "job.schedule.updated",
    "build": "{BUILD_URL}",
    "description": "Job schedule #48213 has been updated.",
    "name": "Job schedule",
    "action": "updated",
    "reference": { "companyID": 1, "jobID": 20417, "scheduleID": 48213 },
    "date_triggered": "2026-12-08T11:02:37+11:00"
  }
  ```
  The outer shape is from the documentation; the exact keys inside `reference` for a schedule event are our guess
  and must be read from a real test event. Each call carries an `X-Response-Signature` header (SHA1 HMAC of the body
  with the subscription's secret).
- **Logs** (`/logs/schedules/`, `/logs/jobs/`): `ID`, `ScheduleID` or `JobID`, `Message`, `Staff`, `DateLogged`.
- **Mobile status log** (`/logs/mobileStatus/`): the status a technician sets in the Simpro mobile app, with
  `Staff`, `WorkOrder {ID, Type, ProjectID, CostCenterID}`, `Status {ID, Name, Color}`, `Latitude`, `Longitude`,
  `DateLogged`. If Redmen's technicians use it, a "travelling" status could trigger the "on the way" message
  without staff pressing notify.

## Records for the service report (Row 77)
Simpro itself holds asset tests in the shape an AS 1851 sheet needs. Whether Redmen records monthly tests here or
only in Redadair Forms is still to confirm.

### 7. Asset at a site
`GET /sites/{siteID}/assets/{assetID}`

```json
{
  "ID": 77120,
  "AssetType": { "ID": 9, "Name": "Fire Detection and Alarm System" },
  "DisplayOrder": 1,
  "CustomerContract": { "ID": 61, "Name": "Fire services 2026", "StartDate": "2026-01-01", "EndDate": "2026-12-31", "ContractNo": "C-0061", "Expired": false },
  "StartDate": "2021-03-01",
  "LastTest": { "Result": "Pass", "Date": "2026-11-26", "ServiceLevel": { "ID": 1, "Name": "Monthly" } },
  "Archived": false,
  "CustomFields": [ { "CustomField": { "ID": 31, "Name": "Location", "Type": "Text", "ListItems": [] }, "Value": "Ground floor lobby" } ],
  "ParentID": null,
  "DateModified": "2026-11-26T10:41:00+11:00"
}
```
Asset type (`GET /setup/assetTypes/{assetTypeID}`): `ID`, `Name`, `Reference {Section, Standard}` (the standard
the asset is tested against), `Description`, `DefaultTechnician`, `Archived`.
Asset custom field types: `List | Text | Date | Numeric | Barcode | Hyperlink`.

### 8. Test result written on the visit
`GET /jobs/{jobID}/sections/{sectionID}/costCenters/{costCenterID}/workOrders/{workOrderID}/assets/{assetID}`

```json
{
  "Asset": { "ID": 77120, "AssetType": { "ID": 9, "Name": "Fire Detection and Alarm System" } },
  "ServiceLevel": { "ID": 1, "Name": "Monthly" },
  "Result": "Fail",
  "Notes": "Zone 3 detector did not respond to test.",
  "FailurePoints": [
    { "ID": 212, "Name": "Detector fails functional test", "Recommendations": [ { "ID": 45, "Name": "Replace detector" } ] }
  ],
  "TestReadings": [
    { "TestReading": { "ID": 6, "Name": "Battery voltage" }, "Value": "26.8" }
  ]
}
```
- `Result`: `NoTest | Fail | Pass`.
- Failure point setup (`/setup/assetTypes/{id}/serviceLevels/{id}/failurePoints/{id}`): `ID`, `Name`, `Standard`,
  `Severity` = `Technician Chooses | Critical | Non-Critical | Non-Compliant | Non-Conformant`.
- Test reading setup (`/setup/assetTypes/{id}/testReadings/{id}`): `ID`, `Name`, `Type`
  (`List | Text | Date | Numeric | Hyperlink`), `ListItems`, `IsMandatory`, `ServiceLevels`.
- The work order around it (`.../workOrders/{workOrderID}`): `Staff`, `WorkOrderDate`, `DescriptionNotes` (work
  completed, HTML), `DescriptionNotesCustomerVisible`, `Approved`, `Blocks` (actual times),
  `WorkOrderAssets[] {Asset, Result}`.

### 9. Test history of an asset
`GET /customerAssets/{customerAssetID}/testHistory/` (also under `/sites/{siteID}/assets/{assetID}/testHistory/`)

```json
[
  {
    "Job": { "ID": 20417, "DateIssued": "2026-11-20", "DueDate": "2026-12-31", "CostCenter": 31562 },
    "Quote": null,
    "ServiceLevel": { "ID": 1, "Name": "Monthly" },
    "TestRecord": { "Employee": { "ID": 27, "Name": "Daniel Reyes" }, "Date": "2026-12-28", "Notes": "Zone 3 detector did not respond to test.", "Result": "Fail" },
    "FailurePoints": [ { "ID": 212, "Name": "Detector fails functional test", "Recommendations": [ { "ID": 45, "Name": "Replace detector" } ] } ],
    "TestReadings": [ { "Name": "Battery voltage", "Value": "26.8" } ]
  }
]
```

## A real Redmen job, as seen on screen (2 Dec 2026)
Two screenshots of one Redmen service job in Simpro (an electrical call-out from November 2024), shown by Fernando.
Client names and phone numbers are left out here on purpose. This is one job only; a monthly test may look different.

### The Activity timeline
The job screen has an Activity panel with a **Timeline**. Each entry has a person, a date, a kind and a message.
Kinds seen, with the filter icons All / System / Schedule / Mobile Status / Work Note:

| Kind | Message as shown | Who makes it |
|---|---|---|
| System | `Job created.` | Office staff |
| Schedule | `Attend site from 14:00 to 15:15.` | Listed under the technician's name, on the visit date |
| Mobile Status | `Mobile status set to Travelling (14:03)` | Technician, in the Simpro app |
| Mobile Status | `Mobile status set to Onsite (14:45)` | Technician, in the Simpro app |
| Work Note | Free text: what was done, what is still wrong, "Photos attached" | Technician |
| Signature | `Technician signature captured (15:00)`, `Customer signature captured (15:02)` | Technician and the person on site |
| Mobile Status | `Mobile status set to Completed (15:06)` | Technician, in the Simpro app |

The job in order: job created (day 1) > first visit the next day: Travelling, Onsite, work note, both signatures,
Completed > a second visit two days later by a different technician (a new Schedule entry; "Last Schedule" at the
top of the panel shows it with the technician and 8:00am - 4:30pm).

What it tells us:
- **Mobile statuses are `Travelling`, `Onsite`, `Completed`.** These are the `/logs/mobileStatus/` records above.
- **`Completed` ends one visit, not the job.** After it the job status was still `JOB IN PROGRESS` and a return
  visit was booked. The hand-over to invoicing follows the job's own status, not the mobile status.
- **One job can have several visits and several technicians.** Our records are per schedule, as planned.
- `Travelling` appeared once in the morning with no `Onsite` after it, then again in the afternoon. A trigger on
  `Travelling` must cope with a repeat on the same day.
- The header shows `Assigned Technicians: A ELECTRICAL SERVICE JOB`: the placeholder name gives the kind of job; the
  real technician is on the schedule.
- The job was created one day before the first visit, so a 2-4 week notice was not possible for it.

### The attendance template, filled in
The job **Description** starts with the template, followed by "REDMEN FIRE PROTECTION SCOPE OF WORKS":

```
Techs Attending: <first name>
Attendance confirmed by:
Name: <person> (<role>) via phone call
Phone Number: <number>
Scheduled Time: 8am onwards
Scheduled Date: Thursday 28th November
OSA Name: <first name>
Access Instructions: <free text>
Materials / Specialty Tools Required: Yes
Materials Location: <free text>
```

The private **Notes** box holds dated lines by the OSA, newest first, for example
`27/11/2024 <OSA> - Called <number>, spoke to <person>. Agreed with schedule and confirmed attendance.` and an
earlier line listing the parts checked with the supplier.

What it tells us:
- **On this job the OSA confirmed the visit by phone, the day before**, and wrote it in two places: the template
  ("Attendance confirmed by") and a dated note. No notice letter is visible on the job.
- So "confirmed" already has a home in Simpro: the template in the job description. Our agent can read it to see
  that staff confirmed a visit another way, and could fill it in (a write to Simpro, so staff approve it).
- "Scheduled Time: 8am onwards" for a schedule of 08:00 to 16:30: a whole-day booking, not an arrival time.

## What this means for the made-up records in Phase 1
- Each made-up job carries a timeline with the kinds above (System, Schedule, Mobile Status, Work Note, Signature),
  the attendance template in its description, and dated OSA lines in its notes.
- Keep the same record split as Simpro: schedule, job, site, site contact, customer, technician, asset, test result.
  Keep Simpro's field names and value lists exactly, so a real connection can replace the made-up records.
- The daily search for visits is a search of **schedules** by date, joined to the job, site and contacts.
- "What the client was told" is not stored in Simpro. We keep our own record per schedule (schedule ID, date, start
  and end time, technician, when the notice went out, the reply) and compare it with the schedule each day.
- Three things need a place Simpro does not give: the "no notices" switch, the "client is leaving" mark and the
  "confirmed" mark. Options are a custom field, a tag or a job note. To agree with Redmen.

## To check on the real build later
- Filtering schedules by `Date` with `between()`, and the exact format of `Reference` / `Project`.
- The keys inside `reference` of a schedule webhook event.
- Which company ID Redmen's jobs use, and Redmen's own status names, tags, custom fields and asset types.
- Whether monthly test results are entered against Simpro assets or only in Redadair Forms.
- The OAuth2 grant type we would be given, and the API call limits.
