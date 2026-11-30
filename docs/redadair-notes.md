# Redadair notes: companies, visit notices and service reports

Background gathered on 30 Nov 2026 from this project and the Hub sandbox (`..\cp-cr-sandbox`).
Reference only. Nothing here is our own design. Sources are listed at the end of each section.

---

## 1. The group (what we know)

| Company / team | What it does |
|---|---|
| **Adair Evacuation** | Evacuation and emergency planning; its clients get advisories when a fire is near their sites |
| **Redmen** (Red Men Fire Protection) | Fire services: sales, operations, technicians, service visits, AFSS |
| **Safetymaps** | Evacuation diagrams; has its own sales team |
| **Business Growth Team** | New leads, meant to flow into the CRM |
| **Fire Industry Academy** | Training (courses and enrolments in Axcelerate / Thinkific) |

- Fire companies in Simpro (company IDs): 1 Red Men Fire Protection (Labrobin Pty Ltd TA Red Men Fire Protection)
  · 55 Firechex · 11 Australian Fire Enterprises · 54 Liverpool Fire Services · 9 Red Men Fire Sales · Adair Fire Audits.
  Sites taken over from another group company keep their older jobs under that company.
- Xero holds invoices and bills for the **5 group companies**.
- Internal projects ("DS Projects Master List"): Emergency Planning Manual (2026-34), Safety Data (2026-09), CRM (2026-07).
- Hub departments with Captains: EPD (evacuation diagrams), AFSS, Job Scoping, Buddy, ADAIR / Adair Sales.

### Systems (from the Hub's stack catalog)
| System | Holds / does |
|---|---|
| **Simpro** | Jobs, quotes, schedules (Dayview), customers, sites, technicians, assets + test history, job costing |
| **Xero** | Invoices, bills, payments |
| **GoFormz** | Forms filled on site, incl. DARN defect notices and client notice letters (now flowing through the Redadair Forms platform) |
| **Google Drive / Sheets** | Documents; GoFormz PDF archive; the sheet every GoFormz submission lands on |
| **Gmail / TeamInbox / Zoho** | Mail; TeamInbox = shared inbox for client confirmations; Zoho = where the CEA watches client replies |
| **Axcelerate / Thinkific** | Training enrolments / online courses |
| **Verizon Connect Reveal** | Van GPS |
| **RSA** | Staff clock-ins |
| **Smartsheet** | (named in the brief; off-limits for Phase 1) |

Google Cloud: Cloud Run, Agent Engine (ADK agents), Gemini Enterprise, RAG Engine (libraries incl. AS 1851),
Cloud SQL, Firestore. Most runs in Sydney.

Sources: `docs/Starter Project Brief – ….pdf`; `cp-cr-sandbox/.claude/skills/workflow-to-agentic/references/stack-catalog.md`;
`origin/main:context/features/afss-background-crew.md`.

---

## 1b. The two projects on the DS Projects Master List (Smartsheet, seen 30 Nov 2026)

| Row | Project Title | Division / Area | Category | Project Lead | Comment (Chris Wyborn, 24/11/26) |
|---|---|---|---|---|---|
| 75 | **Client site visit notices** | Redmen | Agentic AI | brettg@… | "The operations team advises clients of technician site visits **2 to 4 weeks ahead**. This is currently laborious and should be automated." |
| 77 | **Service reports sent to clients** | Redmen | Agentic AI | brettg@… | "**AS 1851 test sheets** for **fire detection and sprinkler monthly testing**, drawn from **GoForms** records, **sent automatically to clients**." |

- Project ID, Project Hub and Project Plan are still empty for both rows.
- "GoForms" most likely means GoFormz (now flowing through the Redadair Forms platform).
- **Service reports = AS 1851 monthly test sheets** (fire detection + sprinklers), not the AFSS. The AFSS / DARN material
  below is related background from the AFSS department.
- AS 1851 is the Australian Standard for routine servicing of fire protection systems; the Hub's RAG Engine has an
  Australian Standards library that includes it.

Source: screenshots of the DS Projects - Master List (Smartsheet), filtered to rows 75 and 77.

---

## 1c. The current process (one technician visit, before and after)

How it works today, all by hand. The visit notice (row 75) is the "before" part; the service report (row 77) is the
"after" part.

| # | Step | Where it comes from |
|---|---|---|
| 1 | Job booked in Simpro: technician, date, travel buffer, plotted in Dayview | Redmen Operations steps 22-32 |
| 2 | Notice sent to the client 2-4 weeks ahead, created by hand in GoFormz | Steps 33-35; row 75 comment |
| 3 | Client confirms; the reply goes to TeamInbox | Steps 36-42 |
| 4 | Technician arrives at the site (the next-day schedule is relayed on ARVOCALL) | Steps 43-45 |
| 5 | Technician tests fire detection + sprinklers and fills in the GoFormz form on the iPad (pass / fail, notes, photos) | Stack catalog; Simpro asset test history |
| 6 | Test results saved from the GoFormz form (Google Sheet + PDF archive in Drive) | Stack catalog |
| 7 | AS 1851 test sheet sent to the client (**how and by whom is not known yet**) | Row 77 comment |
| 8 | If something failed: DARN (defect notice) → quote → repair job | AFSS notes (DARN chain) |

Open questions (for brettg@ / Chris Wyborn):
- Does every **monthly** test visit get a 2-4 week notice, or only the bigger ones (six-monthly, annual)?
- How are AS 1851 test sheets made and sent today (step 7), and by whom?

---

## 2. Client site visit notices (technician visits)

### 2a. Redmen Operations workflow (48 steps, "current as of September 2026", by Darlene Duran)
The person running it is the **OSA (Operations Support Associate)**.

| Task | Steps | What happens | Systems |
|---|---|---|---|
| 1. Find pending jobs | 2-6 | Simpro → Pending Jobs → Service Type filter → jobs with the **orange icon** (still unassigned) | Simpro |
| 2. Assign | 7-11 | Decide the job type → the agent/OSA who handles those technicians → record in Simpro Job Notes → @mention the OSA in Google Chat | Simpro, Google Chat |
| 3. Read the job | 12-13 | The OSA opens the job number and reads the Job Notes for supplies and gear | Google Chat, Simpro |
| 4. Secure supplies | 14-21 | Contact suppliers, compare prices, pick best/lower cost, confirm full coverage and quality, secure the gear. **Motto: "secure the gear, THEN schedule"** | Phone / email |
| 5. Pick technician | 22-26 | Plumbing, waterworks or Mechair → **subcontractor** (compare on cost + quality); otherwise an internal specialist technician | Simpro |
| 6. Plan travel | 27-32 | Google Maps drive time between suburbs + **15-20 min buffer** → plot the job in **Simpro Dayview** | Google Maps, Dayview |
| **7. Client notice** | **33-42** | **Create the notice letter in GoFormz → send to the client → ask them to confirm the arrival → client reviews, agrees, confirms → confirmation to TeamInbox → other divisions take over** | GoFormz, TeamInbox |
| 8. ARVOCALL | 43-45 | Afternoon phone call: the OSA reads each technician their next-day schedule | Phone |
| 9. Close out | 46-47 | Technicians report finished jobs; the OSA updates Simpro | Simpro |

Automation verdict for task 7: **human in the loop**. An agent can create and send the GoFormz notice and chase the
client, but the client's confirmation is the human checkpoint.
The written "SEE NOTE 1-42" text for this workflow is **not** in the repo (only the diagram labels).

Source: `cp-cr-sandbox/.claude/skills/workflow-to-parts/examples/redmen-operations.py` (+ `.html`).

### 2b. AFSS audit visits (extra rules)
- **Arrival window in the notice:** booked start **−15 min to +45 min** (covered 93% of 430 past arrivals).
- **Attendance template** in the Simpro job description: Techs Attending · Attendance confirmed by · Name ·
  Phone Number · Scheduled Time · Scheduled Date · OSA Name · Access Instructions · Materials.
  Checked **2 working days before** the visit; date, time and technician must match the booking (empty on 19 of 20 test jobs).
- Jobs marked **"CLIENT ON STOP / DO NOT SCHEDULE"** are never booked.
- Audit window: due date −90 days … due −1; target = last year's date ± 14 days. 96% of audits were one visit.
- Booked site work is best done first; otherwise a **part audit** with a return visit.
- The **CEA** (client-facing staff) writes the attendance notice + email and watches **Zoho** for the reply.
  **Parked on purpose** in the Hub (notes 33-35, 39-40): it's the human who talks to the client.

Source: `origin/main:context/features/afss-background-crew.md` (sections "The audit planner", "Parked by the user").

---

## 3. Service reports sent to clients

| Document | What it is | Hub status |
|---|---|---|
| **AFSS (Annual Fire Safety Statement)** | Official NSW form v4. Red Men fills Sections 1, 2, 4, 5, 6; the owner fills 3 and 7-9. Each **APFS** (Accredited Practitioner Fire Safety, formerly CFSP) signs for the measures they assessed. Every year, assessed within the 3 months before; copies to the council and Fire and Rescue NSW; displayed with the fire safety schedule. Simpro stamp when issued: **"AFSS sent to Client – name dd/mm/yyyy hh:mm"** (sometimes "AFSS sent to CEA", who forwards it) | Drafter built; 86-96% of fields match the real issued statement. APFS number + Section 6 left for the APFS |
| **DARN (Defect Action Required Notice)** | Technician's GoFormz form for a defect → quote named "DARN FORM - <no.>" → repair job converted from the quote. **Completed only when the repair job is completed**; a declined quote is still reported | Read only; tracked per fire safety measure |
| **Chubb / AFAC client report** | Client report after the audit, two templates | **Parked** (notes 78-80); no blank templates or finished examples yet |
| **Asset Modification Report** + photos | Proof a defect was fixed ("Has defect been fully resolved") | Read by the Repair evidence crew |

### AFSS process stages (Hub's `afss_job_stage`)
background check → AFSS due date (person confirms unless a council letter gives it) → audit plan + booking (person books in
Simpro) → readiness check (2 working days before) → audit on site (APFS) → repairs + APFS review package (person sends it) →
APFS's answer → **release to the client** → the owner's part as the law says.

### Supporting data in Simpro
- Each asset's **test history**: job, service level (Monthly · Six Monthly · Annually · Weekly · 5 Yearly · Annual
  Maintenance), date, Pass / Fail / No Test, technician, failure points (e.g. "Requires pressure test and recharge Level 4").
- **Last service** = newest dated test of any service level. A Fail is not always a DARN.
- **Kinds of job** = placeholder technician name: A TESTING JOB (monthly) · A LEV 1 / LEV 2 SERVICE JOB (six-monthly /
  annual) · A ANNUAL DETECTOR TEST · A FLOW TEST · A WATER SERVICE JOB · A ELECTRICAL SERVICE JOB (repairs) ·
  A PASSIVE JOB · A  CFSP ONLY (AFSS) · A SALES - QUOTE.
- Defects from an audit are mostly the technician notes' numbered items ("#1. …"); "… RESULTS REQUIRED" /
  "SERVICE RECORDS REQUIRED" are requests for records, not defects.
- NSW has **30 statutory fire safety measures** (s79 of the EP&A (Development Certification and Fire Safety) Regulation 2021).
  Most used Red Men asset types: Emergency Exit Lighting, Fire Extinguisher, Smoke/Heat Alarm, Fire & Smoke Doors.
- The AFSS due date (site Cert. Day / Month) is **not in the Simpro API**.

Sources: `origin/main:context/features/afss-background-crew.md`, `origin/main:context/decisions/platform-decisions.md`,
`cp-cr-sandbox/backend/tests/data/afss_note_sample.txt` (example background check output).

---

## 4. What this means for our project
- Our visit notices are drafted 14-28 days before the visit. This **matches the project brief** ("2 to 4 weeks ahead",
  row 75). The Redmen workflow adds that the notice goes out **after the job is scheduled in Dayview**, asks the client
  to confirm, and routes the reply to TeamInbox.
- **Service reports (row 77) are not built yet.** The target: monthly AS 1851 test sheets for fire detection and
  sprinklers, built from GoFormz records and sent to clients automatically. In Phase 1 any version would be a draft
  only (nothing leaves the company), with made-up test records.
- A real notice should carry the **arrival window** (−15 / +45 min) and the **attendance template** fields.
- Hub rule: never send anything to a client and never write to Simpro without a person's approval.

## 5. Still missing (ask for these)
- The 91 AFSS workflow notes: `Downloads\flownote-annual-fire-safety-statement-notes.pdf` (+ flowchart), on someone's PC.
- The full "SEE NOTE 1-42" text of the Redmen Operations workflow.
- A real GoFormz client notice letter (blank + filled example).
- A blank + filled **AS 1851 monthly test sheet** (fire detection and sprinklers) and the GoFormz form the technicians
  fill, plus how and to whom the sheets are sent today. Also the Chubb / AFAC templates.
- Who brettg@ is (Project Lead for both rows) and whether there is a Project Plan yet.
- Who exactly the CEA is, and how TeamInbox hands off to "other divisions".
