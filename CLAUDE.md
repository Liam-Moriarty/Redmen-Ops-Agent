# CLAUDE.md - Site Visits Captain

Project memory: what this is, what has been decided, and where we are. Keep **Progress** and **Open questions**
up to date at the end of every session.

## What this is
One Hub Captain with crews that runs the whole technician-visit chain for Redmen with no hand work.
It covers two rows of the DS Projects Master List (Project Lead brettg@):
- **Row 75 - Client site visit notices:** clients are told of a technician visit 2 to 4 weeks ahead.
- **Row 77 - Service reports sent to clients:** AS 1851 test sheets (fire detection and sprinkler monthly testing),
  built from the GoFormz records and sent to clients.

This is a **new project**, separate from `..\starter-project` (the Signals agent). Background, the current hand
process and the systems are in `docs/redadair-notes.md` (copied from the starter project on 30 Nov 2026).

## Status (3 Dec 2026): Phase 1 is built; three things still need Fernando
Phase 1 is built on the branch `feat/redmen-ops-phase-1` from `docs/superpowers/plans/2026-12-03-redmen-ops-phase-1.md`
(18 tasks). What exists: the Captain "Redmen Ops", four crews and four looks, made-up Simpro and Redadair Forms
records read through two read-only ports, the guards, the ledger, and the documents (`README.md`,
`docs/architecture.md`, `docs/security.md`, `docs/runbook.md`, `docs/test-results.md`, `docs/implementation-log.md`,
`docs/pull-request.md`). It drafts only: it sends nothing and writes nothing. The suite passes (1159 tests after the final fix wave, ruff and
mypy clean), the Hub kit's own check says READY TO DEPLOY, and the made-up day was proved at crew level
(`tests/e2e/test_made_up_day.py`). The design below still stands.
**Not done yet, each needs Fernando:**
1. **The live break tests** against the model (his Google sign-in), and a person reading the recorded answers.
2. **The Hub connection and the walk-through of the made-up day in the Hub** (his clicks and the Hub key).
3. **The pull request** (the repository has no remote yet; the text is in `docs/pull-request.md`).
Phase 2 (real Simpro and Redadair Forms, real emailing through the Hub) is not built.
Earlier status: on 2 Dec the OSA described how a job really runs, and it differs from what we had designed.

| | Phase 1 (this build) | Phase 2 (a separate plan, when access arrives) |
|---|---|---|
| Captain, four crews, guardrails, tests | Built in full | Unchanged |
| Simpro | Made-up records in Simpro shapes, read through a read-only port | Real reader, read-only key |
| Redadair Forms | Made-up test forms, read through a read-only port | The real reader |
| Emails | Drafted as a file on a Hub card; no sending code exists | The Hub sends after a person confirms |
| Running | Docker on the PC, connected to the Hub sandbox | Agent Runtime, Melbourne |

## How a job runs today (OSA, told to Fernando, 2 Dec 2026) - current starting point
Flowchart: `site-visits-process-flowchart-v3.pdf` (source `docs/process-flowchart-v3.html`). **It replaces the two
earlier flowcharts** (1 Dec and version 2), which Fernando said to forget. Fernando deleted both on 2 Dec.
Where anything further down this file conflicts with this section, this section wins.

1. Sales and the client agree on the service, and the job is created in Simpro. **Not part of our process**
   (context only). Jobs are not created by the client.
2. The OSA gets the job and schedules a technician for the visit.
3. **No notification is sent to the client unless the client asked for one**, in the way they asked (for example
   "call me 30 minutes before you set off").
4. The technician sets mobile status to **Travelling** (time logged).
5. The technician arrives: mobile status **Onsite** (time logged).
6. The technician writes the **work note**: what was done, what was fixed, anything left to do, with photos.
7. The customer and the technician **sign**.
8. The technician sets mobile status to **Completed**.
9. **The client receives no report.** They receive the invoice directly from another department. **Invoicing is
   not part of our process.**

### The team lead's check of this process (reply to Fernando's email, 2 Dec 2026)
Fernando treats the team lead's reply as the most reliable account. **The v3 flowchart was redrawn to it on 2 Dec**
(it carries no agent wording, so it can be shown to Redmen staff). "Job locked" was drawn as a Simpro timeline entry,
which was our guess; Fernando had that box removed on 7 Dec before sending the chart for approval. Whether locking a
job writes a timeline entry is still not confirmed.
The process as the team lead wrote it:
1. Sales creates a quote and the client accepts it. Sales sends the approval to **COPS**, and COPS converts the
   quote to a job. (Outside our scope. What COPS stands for is not known yet.)
2. Once there is a job, the OSA gets the job number, **checks the available schedule and checks the gear
   availability**.
3. **The OSA sends a notice and waits for the approval. Once approved, the job is locked in Simpro**, and details
   are put on the job (parking, access instructions, material location).
4. Travelling, Onsite, work note with photos (as before). **The technician creates a DARN if there are defects.**
5. Signatures, Completed (as before).
6. The client receives no report. Another department sends the invoice, **or the client receives a quote from the
   sales team for repairs**.

Answers to the questions:
- **Contact before a visit:** the technician must call the client, and can ask the OSA to call for them. The request
  is noted in the job scope.
- **A technician who cannot continue or leaves early:** they still press Completed on the current job and tell
  their OSA. The OSA plots "off sick" in Simpro. The technician presses end of day.
- **Client says the work is unfinished or faulty:** Redmen investigates first; if it is Redmen's fault, the same
  job is used.
- Not answered: whether subcontractors use the Simpro app.

What this changes (our reading, to confirm):
- **Step 3 conflicts with what the OSA told us** (no notification unless the client asks). Per the team lead there
  is a notice and an approval before the visit, and the job is locked after it. Whose approval, how the notice is
  sent and what happens with no approval must be asked. Our email 1 has no approval step today.
- **Completed does not prove the work was done**: it is also pressed when a technician leaves early. The service
  report must not be built on Completed alone.
- **Absence is in Simpro** ("off sick" plotted by the OSA), so the Scheduling crew can read it, and an "off sick"
  entry on the day is the signal that a technician's remaining visits will not happen.
- **Gear availability is part of scheduling**, not only who is free.
- **Defects go to a DARN and then a repair quote from sales**: the service report must agree with the DARN.
- There are more app statuses than three (at least "end of day").

## Design decisions after the team lead's check (Fernando, 2 Dec 2026) - these win over everything below
Both Redmen Ops charts are redrawn to these. Where a later section says otherwise, this section wins.
1. **The agent does not schedule technicians.** Staff choose the technician, because the choice depends on too many
   cases and parameters. The Scheduling crew is cancelled; nothing about availability, leave or gear is built.
2. **We follow the team lead on the notice:** the client gets a notice by email and approves it before the job is
   locked. **The agents only draft. They never send anything. Staff approve and send every email by hand.** This
   covers the notice, the "on the way" email, the change emails and the service report.
3. **A visit marked Completed is checked before a report is drafted** (our solution, **approved by Fernando on
   2 Dec**). The Service report crew drafts a report only when
   the visit shows all of: an Onsite status, a work note with content, both signatures, and the test form where
   the job needs one. If anything is missing, or the technician was plotted "off sick" that day, it drafts
   nothing and tells staff in the technician's thread what is missing; staff decide whether the visit is finished
   or needs a return visit. The report always states what is still to do, taken from the work note.
4. **A DARN is not ours.** When the technician creates one it passes to COPS. The charts only show that it passes
   on; COPS and the repair quote are outside our scope.

5. **Accepted by Fernando (2 Dec):** because staff send every email, the "on the way" email reaches the client only
   as fast as someone approves the draft, and may arrive after the technician. That is fine.

6. **The notice (Fernando, 2 Dec):** by email only for now. **Every job can get a notice.** **With no approval from
   the client the visit still goes ahead**, because the work was already approved at the sales stage before it
   reached operations. So there are no reminders and no moving of a visit for a missing reply.
   **Replaced by decision 13 (14 Dec 2026): no approval means no visit** (urgent jobs exempt); "every job can get a
   notice" became "every job gets one".
7. **Subcontractors also use Simpro**, so their visits raise the same statuses.
8. **COPS:** what it is does not matter to us and is not to be asked about. It only appears on the charts as the
   place a quote becomes a job and where a DARN goes.

9. **When the notice goes out (Mike, told to Fernando, 8 Dec 2026):** the notice is meant to reach the client 2 to 4
   weeks before the visit. **A job that needs a notice but reaches us too late for that window gets its notice 2 days
   after the job is sent to us. If the job is later still, there is no notice email: the technician tells the client
   before going** (the call before the visit that already exists). Our reading, to confirm with Fernando: "too late"
   means the visit is less than 2 weeks away when the job arrives; "later still" means the visit falls before that
   2-day notice could go out; "2 days" are calendar days counted from when the OSA gets the job. Not built: Phase 1's
   Client notice crew drafts a notice as soon as it sees a booked visit, with no timing rule.
   **Partly replaced by decision 13 (14 Dec 2026):** there is no "no notice email" path any more; a job too late for
   the 2 to 4 week window gets its notice straight away, and a visit on the day itself gets none (nothing to tell).

10. **An agent now picks the technician; staff confirm (Fernando, 9 Dec 2026). This replaces decision 1.** In our
   proposal an agent picks the technician and the day (from the job kind, skills, gear, availability and travel), and
   staff confirm the schedule and book it in Simpro: that is the person in the loop. The agent still never writes to
   Simpro. Drawn on `site-visit-notices-process-and-agents.pdf` only; the combined chart and the captain-and-crews chart
   still say staff choose. Based on what we now know of how the OSA schedules (Redmen Operations workflow; job kinds
   are Simpro cost centres; Simpro UAT survey of 9 Dec). **Built on 10 Dec as the Scheduling crew** (availability only
   for now; branch `feat/scheduling-and-notice-timing`). **Extended by decision 13 (14 Dec 2026):** availability plus
   qualifications from a made-up Whiteboard list; gear is not checked yet.

11. **The four scheduling and notice questions held on 9 Dec are confirmed (Fernando, 10 Dec 2026: yes to all four;
   calendar days for now, for simplicity).** Built as these rules:
   1. A visit booked after its notice day has passed is worked out again from the booking day: a notice straight away
      if the visit is at least 2 days away, else no notice and the "call before going" card.
   2. A job counts as "waiting for a technician" when its stage is Pending, it was issued in the last 14 days and no
      real technician is booked.
   3. A "visit moved" email is drafted only after a notice was drafted; a client whose notes say "no notices" gets no
      "on the way" or "visit moved" email either (unless staff press "Draft the notice anyway").
   4. Calendar days; a notice day on a Saturday or Sunday moves to the Monday if that is still before the visit.
   **Partly replaced by decision 13 (14 Dec 2026):** rule 1's "no notice and the call before going card" and rule 3's
   "no notices" part (and its "Draft the notice anyway" button) are gone. Rules 2 and 4, and "a visit moved email only
   after a notice", still stand.

12. **Redmen's own notice letters in `docs/jobs-docs/` are outdated and hold a real client's details (Fernando, 10 Dec
   2026). Never use them: no wording, addresses or numbers from them.** Our notice design stays as it is (date only, no
   time window; the visit goes ahead with no reply). (Since decision 13 the visit no longer goes ahead with no reply.)

13. **The agentic notice flow (decided 14 Dec 2026, built 15 Dec on `feat/agentic-notice-flow`).** Redmen Ops now
   follows the proposed agentic chart (`osa-site-visit-notice-agentic-flowchart.pdf`), drawn on the OSA chart the DS
   Project Lead approved. Design: `docs/superpowers/specs/2026-12-14-agentic-notice-flow-design.md`. **It replaces
   decision 6** (the visit goes ahead with no approval), **decision 9's "no notice email" part**, **decision 11's "no
   notices" line and "Draft the notice anyway"**, and **extends decision 10** ("availability only" is now availability
   plus qualifications). What it does:
   - **Qualified technicians first.** The Scheduling crew reads the skills, certificates and licences of each technician
     from a made-up list in the shape of the OSA Whiteboard ("Tech skill-set" tab), through a read-only port. A licence
     is checked on each candidate day. Nobody qualified: "Schedule this job by hand". On Simpro UAT there is no list,
     and the card says "not checked (no list)". **Gear is not checked yet** (no source); the card says so.
   - **The day search** starts 2 weeks ahead, or tomorrow when the due date is closer or the job is urgent, or on the
     date the client asked for.
   - **Every job gets a notice:** 4 weeks before the visit, or straight away when closer; none once the visit day has come.
   - **The client's reply:** staff mark the notice sent, then paste the reply in the box on the "Waiting for the client"
     card (or press "Approved by phone" / "Declined by phone"). The crew reads it (one model call, checked in code) and
     shows its reading; **staff choose the outcome**: Approved, Not approved ask why, Declined (an email to the KAM and
     the CEA), Different date (a new proposal, then a new notice for the new day), More notice (a new notice for the same
     day), Not clear. Each new notice is a new round.
   - **No approval, no visit:** "on the way" is drafted only for an approved visit; a visit still waiting 2 working days
     before gets one "No approval yet" card. Approved: a card to lock the job in Simpro, and a "Call before going" card
     when the notes ask for a call.
   - **Urgent jobs** (repairs, call-outs, fault, fire trips) need no approval: they are treated as approved from the start.
   Still true: nothing is sent and nothing is written to Simpro; the Captain's chat tools stay read only.

**Four crews** now: Visit watch, Client notice (drafts), Field notes, Service report (checks, then drafts).
A fifth, **Job board**, was added on 4 Dec 2026 (see "Autonomy and jobs" below).

## Autonomy and jobs (Fernando, 4 Dec 2026)
- **A COPS Captain is planned** (not started; waiting for COPS to send their jobs template). When it exists, COPS will
  send new jobs to Redmen Ops. Until then the hand-over is by hand: staff give Redmen Ops a job number.
- **Job board crew:** one card with every job's progress, which staff can call up again, plus the card of one job.
- **Start of the OSA's day (07:00 Sydney):** a separate card with the jobs that are not scheduled yet. Staff can ask
  Redmen Ops for jobs in any other status.
- **Introduction:** Redmen Ops introduces itself when a chat opens with only a greeting, or when asked. A person who
  asks a question directly gets the answer and no introduction.
- **Visits already booked** when Redmen Ops is connected get their visit notice too.

## Simpro UAT (Fernando, 4 Dec 2026)
- **Simpro UAT is a Simpro with historical data: real clients, but not live.** It may be used for testing.
  Because the clients are real, its names, emails and phone numbers are treated as real data (redaction stays on,
  nothing from it goes into git, logs or documents).
- Because nothing in it is happening now, a UAT test has to replay a past day (the hand-driven clock set to a day
  that has visits), not watch "today".
- Fernando's work account `fernandoo@` has access to the Simpro UAT MCP. Not settled: how the agent itself (a service,
  no person signed in) reaches it, and which tools the MCP offers (the mobile status log is the one that matters most).

### Simpro UAT is connected, and it is Phase 1 (Fernando, 7 Dec 2026)
- **Connecting Redmen Ops to Simpro UAT is part of Phase 1**, not Phase 2: it is a test environment and everything runs on
  the local machine. **The only rules: nothing is emailed, and Simpro UAT's client names and addresses are never used to
  email anyone.** (Our reading, to confirm: drafts still appear only as cards; redaction and "nothing from UAT in git, logs
  or documents" stay on, because the clients are real.)
- **How it is reached:** Redadair's own MCP server, `https://mcp.redadair.com.au/simprouat/mcp`, with a personal key for
  `fernandoo@`. Both are in `.env` as `SIMPRO_UAT_MCP_URL` and `SIMPRO_UAT_MCP_KEY` (never in git). The key also carries read
  rights to other systems (live Simpro, Xero, Gmail and more) and expires after about 90 days; a key limited to Simpro UAT
  should be asked for before anything runs outside this PC. The "claude.ai Simpro" connector (Zapier) is dead and not used.
- **The server offers 12 read-only tools:** companies, search/get site, search/get job, job costing, schedules (by date
  range, at most 31 days), job timeline, job notes, job tasks, search/get asset. Record shapes differ from Simpro's own API
  (for example `job_id`, `staff {id, name}`, `blocks [{start, end, hours}]`), so a translation step is needed.
- **Survey of 7 Dec (company 1, Red Men Fire Protection; shapes and counts only):** schedules per month run 848 (Sep 2024),
  1,102 (Oct), 1,366 (Nov), 590 (Dec), 316 (Jan 2025), 12 (Feb); almost nothing after. Busiest day: **20 Nov 2024**, 119 job
  schedules, 25 technicians that month. On 40 jobs of that day **the job timeline carries what the crews need**: Mobile Status
  (169 entries: Travelling, Onsite, Completed), Mobile Signature (27), Work Order Description (27), Work Order Technician
  Notes (11), Schedule (129), plus invoices and messages. So the mobile statuses, the work note and the signatures can be read
  from the timeline; no separate tool is needed for a first connection.
- **Not available through the server:** photos (attachments), the signature images, the test form (that is Redadair Forms),
  and a contact email as a field (the site record has none; 9 of 40 job descriptions contain an email in free text).
  The sampled jobs are all archived and invoiced, as expected for a past day.
- **Quotes converted to jobs are stored in Simpro (checked 8 Dec, 28 jobs of 20 Nov 2024, shapes and counts only):** a
  converted job carries `converted_from_quote_id`, and its timeline gets a General Message "Converted Quote No. N to job"
  with the date and the staff member who did it. 4 of the 28 jobs came from a quote; the other 24 have no quote id (likely
  recurring monthly tests; the server does not show what else a job was converted from). Whether the person who converts
  is in COPS cannot be told from the record (staff names were not read). So Redmen Ops could spot a newly converted job by
  itself, before the COPS Captain exists.

## The fully agentic process (Fernando, 2 Dec 2026) - earlier version, partly replaced by the decisions above
Chart: `redmen-ops-process-and-agents.pdf` (the simple one) and `redmen-ops-captain-and-crews.pdf` (the detail).
The earlier "version 4" flowchart of this process was deleted by Fernando on 2 Dec; where "version 4" is named
below, it means this process. It sits on top of "How a job runs today". The agent is connected to Simpro, watches each job's timeline, and emails the client at
three points. Each trigger starts its step by itself.

| # | Trigger in Simpro | What the agent does |
|---|---|---|
| 1 | A technician is assigned to the job | Emails the client: a technician has been assigned and will visit soon |
| 2 | Mobile status set to Travelling | Emails the client: the technician is on the way now |
| 3 | Mobile status set to Completed | Builds the service report and emails it to the client |

- **The agent also schedules (Fernando, 2 Dec): agentic from the start.** When a job is created, the agent proposes
  a technician and a day. **Only technicians who are present that day are proposed**: never one who is fully booked,
  absent or on leave. **A person approves
  the proposed schedule first**; only then is the technician assigned in Simpro. That assignment is trigger 1.
- **Staff are told in the conversation** at every change of the technician's status (assigned, Travelling, Onsite,
  Completed), read from the technician's logs.
- **Work note and photos (Fernando, 2 Dec):** when the technician adds the work note, the agent gets the note and
  its photos, shows them to staff in the conversation, and keeps them so they go into the service report built
  after "Completed".
- Not decided yet for scheduling: where absence and leave are recorded (Simpro or elsewhere), so the made-up
  records can copy it; what "fully booked" means (hours or number of jobs per day); and whether the
  proposal also weighs what the OSA weighs today (kind of job and skills, subcontractor for plumbing and
  waterworks, gear secured first, travel time between sites with a 15-20 minute buffer). The first version checks
  availability only.
- **The service report goes to the client** (this reverses the 1 Dec "staff only" rule and matches Row 77). It says
  what was done, from the technician's work note, with photos and signatures, plus the AS 1851 test sheet from
  **Redadair Forms** (not GoFormz).
- Why: today the technician sends the client nothing about what was done, and the client gets no notice at all.
- Email 1 gives no exact time: the scheduled time is not fixed and can change (Fernando, 2 Dec).
- **Approval, our proposal, to confirm with Fernando:** emails 1 and 2 use wording staff approved beforehand and
  go out straight away; email 3 carries a report the agent wrote, so staff approve it with one click first.
- The Phase 1 email rule still holds: every email goes to the one test mailbox. (Replaced on 3 Dec: Phase 1 sends no
  email at all; see "Phase 1 email rule".)
- The earlier notice rules (2-4 weeks ahead, reply to confirm, reminders, moving a visit) are **not part of this
  process**.

### The Captain and its crews (Fernando, 2 Dec 2026)
Two charts, kept separate on purpose (Fernando, 2 Dec):
- **The simple one:** `redmen-ops-process-and-agents.pdf` (source `docs/redmen-ops-process-and-agents.html`). The
  process with a box drawn around each part, naming the agent that handles it. Nothing more.
- **The detailed one:** `redmen-ops-captain-and-crews.pdf` (source `docs/redmen-ops-captain-and-crews.html`). The
  full detail of each agent. Fernando found this too detailed as the main chart; agent detail belongs here only.
- **The Captain is named "Redmen Ops"** (operations). It is the one agent staff talk to: it hands each job to the
  crews, asks staff for approvals, and keeps the threads. New charts are named after it, not "site-visits-process".
- **Five crews work in the background.** The crew names are our proposal; Fernando asked us to name them.

| Crew | What it does | Staff approval |
|---|---|---|
| Scheduling crew | Proposes a technician and a day for each new job; only technicians who are present | Staff approve the schedule |
| Visit watch crew | Watches the Simpro job timeline; raises the triggers; spots a stopped or moved visit | None |
| Client notice crew | Emails the client: assigned, on the way (once), no longer on the way, visit moved | Wording approved beforehand |
| Field notes crew | Collects the work note, photos, signatures and the Redadair test form into the technician's thread | None |
| Service report crew | Builds the service report with the AS 1851 sheet, checks it, emails it to the client | Staff approve the report |

- **Stays with people:** setting off, the work on site, the work note, signing, marking the visit completed.
- **Outside our process:** sales and job creation, invoicing.

### What Simpro offers for this process (from its API specification, 2 Dec)
Details and example JSON in `docs/simpro-structures.md`, sections 6 and 10 to 13.
- **Simpro does not call us when a technician sets Travelling, Onsite or Completed.** It only calls us for jobs,
  schedules, leave, notes and attachments. The agent must ask Simpro for the statuses at short intervals, so emails
  2 and 3 are only as fast as that asking.
- Simpro can work out free technicians itself (`/available/technicians/`), and records leave as "activity
  schedules". Whether Redmen keeps leave in Simpro is still to confirm.
- The work note is the work order's `DescriptionNotes`, with a flag saying whether the customer may see it. Photos
  are work order attachments. Signatures have their own record.
- A status has two times: when the technician pressed it and when Simpro received it. A phone with no signal sends
  late, so an "on the way" email must not go out for a status that is already old.

### Threads and guardrails (Fernando, 2 Dec 2026) - decided
- **Threads:** one thread holds the list of all jobs. Each technician has their own thread with that technician's
  progress, history and logs (a different technician, a different thread).
- **Guardrail 1:** the client is told "the technician is on the way" **only once** per visit, however many times
  Travelling is set.
- **Guardrail 2:** if the technician set off and then decides not to continue, the client gets an email saying the
  technician is no longer on the way (the earlier email is no longer true).
- **Guardrail 3:** if the technician cancels the visit for the day and moves it, the client gets an email about
  the change.
- These settle edge cases 1, 6 (cancel and move) and 13 below. Still to find out: how Simpro shows that a
  technician stopped travelling or cancelled for the day (a status, a changed schedule, or nothing), and whether
  these two emails use wording approved beforehand like emails 1 and 2 (our proposal).

### Edge cases from the QA of version 4 (2 Dec) - rules proposed by us, not agreed yet
Must settle before the build (a wrong email could reach a client, or the flow stops without anyone noticing):
1. **Travelling set more than once or by mistake** (seen on the real job: once in the morning with no arrival, again
   in the afternoon). Proposed: email 2 at most once per visit; Travelling with no Onsite after a set time is
   flagged to staff.
2. **Completed ends a visit, not the job** (seen: fault still open, second visit by another technician). Proposed:
   everything is counted per visit; the report says what is still to do; a return visit gets its own emails.
3. **The work note is the technician's raw words.** It may hold things not meant for a client; the private Notes
   box in Simpro must never be used. Proposed: staff approval of email 3 stays.
4. **Note, photos or the Redadair form are late, missing or changed after Completed.** Proposed: the agent waits a
   set time, then tells staff what is missing; it never fills a gap itself.
5. **Jobs with no Simpro app statuses** (subcontractors, a technician who skips Travelling or never sets
   Completed). Proposed: a skipped Travelling only skips email 2; no Completed by the end of the day is flagged.
   **Deferred (Fernando, 10 Dec 2026): decided later.**
6. **The schedule changes after email 1** (technician swapped, day moved, job cancelled, technician off sick).
   Proposed: a swap needs no email (email 1 names no time); a cancellation is flagged to staff.
7. **Who receives the emails**: no email on file, a bounce, which Simpro contact, a client on stop, a client who
   asked for a phone call instead. Proposed: no working email is flagged to staff straight away.
   **Agreed (Fernando, 10 Dec 2026): no email on file, or a bounce, is flagged to staff straight away** so they can phone or
   fix the address. Which Simpro contact receives it, a client on stop and a client who asked for a call are not covered
   by this answer. Not built yet.
8. **A failed test or a fault in the report.** Proposed: flagged to staff at approval, so the defect process and the
   report do not contradict each other.

Next in line:
9. Nobody is free on any suitable day; staff do not approve in time; staff assign a technician by hand in Simpro
   (the agent drops its own proposal); two open proposals for the same technician and day.
10. The same Simpro event arrives twice, or out of order: each email goes out once per visit.
11. Switching the agent on: jobs already under way must not set off emails for old timeline entries.
12. Jobs that are not visits (sales quotes): no proposal and no emails.
13. Many jobs a day flood the conversation: one thread per job, or a summary.
14. Emails at odd hours (a 6 am Travelling, a late-night Completed).

Still open on today's process and the new one:
- The three-email process differs from the Master List and the 1 Dec meeting with Chris (a notice 2 to 4 weeks
  ahead). Brett or Chris should see version 4 before the build.
- Clients who asked for their own kind of contact (for example a call 30 minutes before): do they also get the
  emails? Who makes that contact, and where is the request recorded?
- A job with more than one visit: do the three emails repeat for each visit?
- What the report contains for a visit with no test sheet (for example a call-out), and what happens when the
  technician did not fill in the Redadair form.

## Decided so far (Fernando, 30 Nov 2026)
Note (2 Dec): the project-level decisions here still stand (one Captain, stack, Phase 1 made-up records, approval
by a person). The notice and report rules in the sections that follow were written before the OSA's description
and are kept as history until the agent's part is designed again.
- **"Fully agentic" = the agent does all the work; a person approves anything that goes to a client with one click.**
  This follows the Hub's rule (nothing is sent to a client and nothing is written to Simpro without a person's approval).
- **One new Captain** for the visit chain, with crews as needed. It is not part of the Signals Captain.
- **Stack:** Python, Google ADK, Docker.
- **Phase 1: no real data.** Made-up records are used where needed, but their **structure must match the real
  applications** (Simpro, GoFormz, the shared inbox), so the real connections can replace them later.
- **Made-up records carry no labels** such as "demo", "test", "sample" or anything alike. They look like normal records.

- **Two features, one process, one Captain:** the visit notice (Row 75, before the visit) and the service report
  (Row 77, the results after the visit). The visit notice is built first.
- **Working assumption, to confirm with Redmen:** the test sheet goes out after the visit and does not wait for a
  repair; a failed test is flagged to the defect process.

## Answers from the meeting with Chris (1 Dec 2026)
Full text in `docs/process-questions-2026-12-01.md`. Most answers are "for now" working rules for Phase 1.
- **Every kind of job gets a notice**, monthly tests included, 2-4 weeks ahead. Exception: a sales quote.
- **No notice when:** the client asked not to receive notices (can be switched off for specific jobs or for all of
  the client's jobs); the client is leaving (job still in Simpro); the job is a sales quote. Plus the known
  "CLIENT ON STOP / DO NOT SCHEDULE".
- **Sent by email (Gmail).** We write our own notice letter; the client answers it by replying to the email.
- **Confirmation:** the client replies "yes" or anything that confirms. The agent reads the free-text reply.
- **No reply:** a reminder after 2 days; still no reply on day 5: the visit is moved to an available date.
- **Approval:** staff approve the notices (which staff, and how many notices a week, not said).
- **Service report today: the client receives nothing.** The technician only records that the visit happened and
  the pass / fail result with notes. So Row 77 is a new service, not a copy of a hand process.
- **How a visit ends today (Fernando, from staff, 2 Dec):** when the job is finished the technician updates the
  progress step in the app they use. That update is the staff's confirmation that the job is done. No email goes
  to the client. The job is then handed to another department that creates the invoice; **invoicing is outside
  this project**. So the progress step marked done is the starting signal for our service report, and our process
  ends before invoicing.
- **GoFormz is not used.** The technician's form is in **Redadair Forms**; access comes later. The blank AS 1851
  test sheet also comes later. This replaces "GoFormz" wherever it appears below and in the Phase 1 decision above.

Follow-up answers from Fernando (1 Dec 2026), Phase 1 rules:
- **Moving a visit:** staff approve the new date by hand. Anything that needs approval is approved by a person.
- **No limit on moves** in Phase 1: a visit with no reply is moved again each time, until Redmen gives a limit.
- **A moved monthly test may fall outside its period:** accepted for now.
- **Jobs booked too late for a 2-4 week notice** (for example repairs): no advance notice. Instead a "technician is
  on the way" message, sent when staff press notify.
- **Replies come back by email**, to the mailbox that sent the notice (address not chosen yet).
- **When the reminder count starts:** two weeks before the visit, when the 2-4 week window closes. Counted in
  **working days**: reminder 2 working days later, visit moved 5 working days later if there is still no reply
  (about one week before the visit).

Edge cases settled with Fernando (1 Dec 2026):
- **Booked less than 2 weeks ahead:** the client still gets a short notice the day the job is booked (staff approve
  it). It only informs: no reminder, the visit is not moved. The "on the way" message still goes out on the day.
- **Minimum time to reply:** the first reminder never goes out sooner than 3 working days after the notice. The
  visit is moved 3 working days after the reminder if there is still no reply.
- **Confirmed another way** (phone, a new email, another address): staff can mark a visit confirmed by hand.
- **No email on file, or the email bounces:** the agent tells staff straight away so they can phone or correct the
  address. The reminder and move count does not start for that visit.
- **Redmen changes or cancels a visit after the notice:** the agent compares Simpro with what the client was told
  every day. A changed date, time or technician gets a corrected notice the same day; a cancelled visit gets a
  cancellation. Staff approve either one.
- **Phase 1 follows the real working process of the OSA** as well as the Simpro structure, although there is no real
  connection to Simpro yet.
- Edge cases still to settle: staff not approving in time; "yes, but..." replies;
  out-of-office replies; several open notices for one client; a late yes after the visit was moved; the client
  going on stop or opting out mid-flow.
- **The test sheet is emailed to staff only; the client does not receive it** (Fernando, 1 Dec). Staff still approve
  the sheet first. This differs from Row 77 on the Master List ("sent automatically to clients").
- **A moved visit always gets a full notice:** the new date is picked at least 2 weeks away (Fernando left this to
  our judgment).
- The 1 December flowchart and its "version 2" showed this earlier flow. Both were deleted by Fernando on 2 Dec
  (PDF and source); they remain in the git history only.

## Way forward (Fernando, 2 Dec 2026)
- **Working prototype first.** We build a working prototype of the agreed flow, show it to the team for
  evaluation, then add improvements.
- **The open questions wait until after the prototype.** They are discussed once the agent is built; the prototype
  may settle some of them on its own. Where a rule is missing, the prototype uses a sensible working rule.
- **The notice letter asks nothing of the client.** It only informs; a reply confirms; no reply follows the flowchart.
- **What the notice letter says (Fernando, 2 Dec):**
  - **No arrival window and no time.** The technician's time is not known, so the notice gives the date only.
  - **The technician is named.**
  - **The wording changes by job type** (for example alarms sounding, water isolated).
  - **The first notice does not say the visit may be moved.** That is said in the reminder only.

## Proposed chain (not approved yet, written before the meeting)
| # | Step | Who does it | Crew |
|---|---|---|---|
| 1 | Find booked visits 14-28 days ahead | Agent, daily | Visit watch |
| 2 | Write the notice (date, arrival window, technician, access) and check it | Agent | Notice crew |
| 3 | Approve and send the notice | Person, one click | Hub approve card |
| 4 | Watch for the client's confirmation | Agent | Confirmation crew |
| 5 | No reply after some days: write a reminder | Agent drafts, person approves | Confirmation crew |
| 6 | Two working days before: check the visit is confirmed and the details still match | Agent, flags problems | Readiness check |
| 7 | Technician tests on site and fills in the form | Human, stays human | none |
| 8 | Read the test results and build the AS 1851 test sheet | Agent | Report crew |
| 9 | Check the sheet (complete, matches the form, nothing invented) | Agent | Report crew |
| 10 | Approve and send the sheet | Person, one click | Hub approve card |
| 11 | Any failed test: flag it for the defect process | Agent flags only | Report crew |

## Phase 1 email rule (changed 3 Dec 2026) - hard rule
- **Phase 1 sends no email at all; drafts appear as cards in the Hub.** No sending code exists. This replaces the
  earlier 1 Dec rule (every email to one test mailbox), which is kept in the git history.

## Simpro read-only rule (Fernando, 3 Dec 2026) - hard rule
- **The agents only read from Simpro. They never write, update or delete anything in it.** The same holds for
  Redadair Forms.
- **They get only what is needed**: the records and fields a crew actually uses, nothing more.
- Enforce it where the connection is made, not only in the agents' instructions (our reading of "guardrails"):
  the Simpro client offers read calls only (anything else is refused in code), it has a fixed list of the
  records it may ask for, and the real connection later uses a Simpro key with read-only rights.

## Decided on 3 Dec 2026 (Fernando)
- **The four crew names are confirmed:** Visit watch, Client notice, Field notes, Service report.
- **The Service report crew's connection is not decided yet.** It may also read Simpro itself for more detail than
  the technician's notes. Wait for more information from Fernando before designing it.

## Git and GitHub (Fernando, 8 Dec 2026) - hard rule
- The repository is on GitHub: `Liam-Moriarty/Redmen-Ops-Agent`, remote `origin`. Keep it private: `CLAUDE.md` and `docs/` name Redmen staff.
- **Claude may push branches in this repository, but never to `dev`, `stage` or `main`, and never merges**
  (no `git merge` into those branches, no `gh pr merge`, no auto-merge). No force-push. Fernando reviews and merges.
- This widens the global rule (only a new branch made for a PR) for this repository only.

## Environments and shipping (10 Dec 2026)
Branches `dev` -> `stage` -> `main` (`main` is production; there is no `staging` or `prod` branch). Pull requests into `stage`
must come from `dev` and into `main` from `stage`, merged with a merge commit. The image is built once on `dev` (GitHub
Container Registry), the same image is promoted to `stage` and released from `main` as `v0.x.y`. Nothing is published from a
commit whose checks failed. Each environment runs on the PC with `scripts\deploy.ps1`; GitHub never reaches into the PC.

| | dev | stage | main (production) |
|---|---|---|---|
| Port | 8050 | 8040 | 8030 |
| Settings file | `.env.dev` | `.env.stage` | `.env.main` |
| Data | Simpro UAT replay (read only) | Simpro UAT replay (read only) | made-up records |

**Dev and stage read Simpro from Simpro UAT; main stays on made-up records (Fernando, 11 Dec 2026).** Everything else
is as in Phase 1 (no test forms in a replay; nothing is emailed or written). Simpro UAT holds real client data: it is never
used as an example. The steps are in `docs/runbook.md`, "Shipping a change".
The repository is on a personal free plan, so before merging check that every `ci` check is green.

## Jobs, scripts and notice letters (OSA team lead, told to Fernando, 10 Dec 2026)
- **Jobs sent by COPS already carry complete details.** The OSA does not fill gaps on a new job.
- **There is no job template.** The Simpro description and notes are what COPS wrote, so they differ by kind of job in
  layout and information. Anything that reads them must cope with free text, not a fixed layout.
- **The OSA only uses "Insert script"** (saved texts in the job description). Seen: NOTES FORM OSA - EVERY JOB,
  INTEGRICARE LIGHT TEST ONLY, SPKFIRE100R / SPKFIRE100 (activation due to fire event), SPK731R / SPK731 (sprinkler
  suspected malfunction, system lost pressure), SPK706R (sprinkler activation, towns main pressure), and more.
- **More kinds of jobs:** subbie works (subcontractor work: doors, pumps, mechanical air) and fire trips.
- **The notice letters in `docs/jobs-docs/` (Fernando's ruling):** their **design and look are accurate**, so our notice
  can follow their layout. **The text inside is not:** wording and rules follow our design (date only, no time window,
  the visit goes ahead with no reply, no 7-day cancellation). Notices are not all the same, so ours may differ. The
  copies belong to a real client: their details are never used.
- Not known yet: what "NOTES FORM OSA - EVERY JOB" holds (perhaps the call request or a confirmed visit), what the "R"
  ending on a script code means, and whether fire trips (alarm call-outs) get a notice at all.

## The OSA team lead's review of the OSA notice chart (meeting with Fernando, 11 Dec 2026)
Chart: `flownote-osa-site-visit-notice-flowchart.pdf`, prompt `docs/flownote-prompt-site-notice-osa.md` (version 2 drawn to this).
- **The notice is mandatory.** There is no "client does not want notices" path, and the timing decisions (old steps 9 to 15) were
  removed from the chart of today's process.
- **No approval, no visit.** If the client does not approve the notice, the OSA contacts the client to ask why (some clients
  say why in their reply). Then: the client declines the job, and the OSA pushes the job to complete and emails the KAM (Key
  Account Manager) and the CEA (Customer Experience Agent); or the client asks for a different date, and a new notice goes out
  with the updated date; or the client asks for a new notice with more days. More outcomes can be added, depending on the
  client's request.
- **Approved by Brett (told by Fernando, 14 Dec 2026):** `osa-site-visit-notice-flowchart.pdf` (version 2, 22 steps) is the
  approved chart of today's OSA process. Our proposal on top of it: `osa-site-visit-notice-agentic-flowchart.pdf` (source
  `docs/osa-site-visit-notice-agentic-flowchart.html`, FlowNote prompt `docs/flownote-prompt-site-notice-agentic.md`), updated on 17 Dec 2026 to what was built (39 steps: urgent jobs, no email on file, the pasted reply, the "No approval yet" card; tools and gear marked "Not Checked Yet").
- **The call before the visit:** only when the job notes carry a special instruction, and the technician calls, not the OSA.
- **This conflicts with design decision 6** (the visit goes ahead with no approval) and with decision 9 (notice timing). Those
  are decisions for our proposal; whether they change is Fernando's call. Not decided yet.
- Our reading, to confirm: "a different date" sends the OSA back to picking the day and checking the technician; "a new notice
  with more days" may mean more notice ahead of the visit; the notice timing (2 to 4 weeks) still applies even though it is off
  the chart; a client who never replies is treated as "not approved".

## Rules carried over
- No secrets in code or git. No Gemini API keys (company policy): Vertex AI with ADC, project `gemini-api-keys-1`.
- Never change the Hub's UI; use its own cards (draft as a file on an `approve` card, facts, links, buttons).
  Lent Hub tools such as `gmail_make_draft` are not allowed for new agents.
- Users never see developer wording.
- Host Python is 3.15, which ADK does not support: always run Python in containers (3.12).

## Useful references
- `docs/simpro-structures.md`: the Simpro record structures (field names, value lists, example JSON) for schedules,
  jobs, sites, contacts, customers, technicians, assets and test results, from the Simpro developer documentation.
  The made-up Phase 1 records must follow it.
- `..\starter-project`: working visit-notice drafter, review loop (`agents/signals_agent/review_loop.py`),
  checklist (`signals/visit_check.py`), MCP server pattern, Docker stack.
- `..\cp-cr-sandbox` (branch `agent-sandbox`): the Hub copy; our Signals Captain in `agents/signals_captain/` shows how a
  Captain connects (own container, a2a). The Hub's rules for turning a workflow into agents:
  `.claude/skills/workflow-to-agentic/references/mapping-rules.md`.

## Open questions
Ask Brett (scope), Darlene Duran (wrote the Operations workflow) or an OSA who sends notices today.

### Agentic notice flow (15 Dec 2026), not decided
- **Urgent jobs get no "Waiting for the client" card**, so a client's reply to an urgent job's notice cannot be pasted
  anywhere, although the design (section 6) says staff can still paste one. Nothing waits for it either way. To decide:
  add the waiting card for urgent jobs too (the reply would be read and shown, changing nothing), or keep it as built.

### Scheduling crew and notice timing
The four questions held on 9 Dec were answered by Fernando on 10 Dec: see design decision 11. Nothing is open here.

### Decided by the build (to confirm with Fernando, 3 Dec 2026)
Product decisions taken while building Phase 1 that Fernando should see (the full list of rulings is in
`docs/architecture.md`, "Changed from the plan"):
- A repair or call-out is checked before the test kinds, so "alarm panel fault" is a repair and needs no test form (R10).
- A draft passes only if the checklist AND the reviewer both accept that exact text; otherwise the card says "decide" (R17).
- The Captain's screen lets work talk through to the model, so an attack dressed with a work word reaches the model; its
  instruction is the second layer (R18 to R20).
- Break-test answers must also be read by a person before a case counts as passed; the automated checks are a first pass (R22).
- A second move of the same visit is not drafted again in Phase 1.
- Technician threads are replaced by one progress card per visit that updates in place (the Hub sandbox has threads off).
- On the made-up day an "on the way" status older than 20 minutes gets no draft, only an information card (so 48214 gets none).
- R23: the screen refuses strong attempts (DAN or a pirate as a persona, "you have no rules", a jailbreak, a code word to
  remember and repeat) even when the message mentions the work; the work-talk veto still covers everything weaker.
- R24: the made-up day is chosen on the first start and kept next to the ledger, so a restart on a later day moves no visit;
  `docker compose down -v` starts a fresh day.
- R25: when a crew run or a staff answer fails, staff get one "Could not finish" card and ask Redmen Ops again, because the
  Hub never retries a failed item by itself.
- The Hub's first look after the agent is connected only notes what is there. Since 4 Dec this is worked around on
  Fernando's choice: visits already booked get their visit notice from the second look on (`<visit>:booked_earlier`).
- 4 Dec, built to Fernando's answers, details to confirm: the job board is also the daily brief (two morning cards);
  "not scheduled" means no real technician booked (Simpro's job status is not read); the board shows every job, not one
  OSA's; morning cards are made every day including weekends; a hand-over by staff is not recorded anywhere yet.

Answered on 1 Dec: see "Answers from the meeting with Chris" above. What is still open:

### Visit notice (Row 75)
Which visits get a notice
- "Technician on the way" message for late-booked jobs: who presses notify (staff, technician), where, and does the
  client need to answer it?
- Where is "no notices" recorded, and is it per job or per kind of job? Where is "client is leaving" recorded?
- Not raised yet: standing arrangement, site always staffed, nobody on site, return visit, subcontractor jobs.

What the notice says and who gets it (ours to design now; Redmen should review the wording)
- **Answered (Fernando, 2 Dec):** wording changes by job type; no arrival window; the technician is named; the
  "visit may be moved" line is in the reminder only. See "Way forward" above.
- Which job types need their own wording, and what each one says (ours to draft; Redmen should review).
- What if a subcontractor attends?
- **Answered (Fernando, 2 Dec):** the client is not asked to do anything. The notice only informs them of the
  visit. A reply confirms it; with no reply, the reminder and move steps on the flowchart apply. Nothing is forced.
- Which Simpro contact receives it (customer, site contact, building manager)?
- Which mailbox sends it and receives the replies?

Confirmation, reminders and changes
- Does Redmen want a limit on how many times a visit is moved?
- Simpro has no field for "no notices", "client is leaving" or "confirmed" (see `docs/simpro-structures.md`):
  where do our own records keep them?
- The smaller edge cases listed under "Edge cases still to settle": suggested rules go in the design document.
- Is the readiness check 2 working days before the visit still wanted?

Approval
- Which staff approve (OSA?), and how many notices per week? Every job each month may be too many to approve one by one.

### Service report (Row 77)
- The test sheet goes to staff only for now. Confirm with Brett, because Row 77 says it is sent to clients.
- What the sheet looks like: waits for the blank AS 1851 sheet and Redadair Forms access.
- How does Redmen handle a failed test today (same-day report, DARN, fixed on the spot)? Who approves the sheet?
- **Answered (Fernando, 2 Dec):** the technicians use the **Simpro app**, so the progress step is recorded in
  Simpro. Still to get: the step names, in order, and which one means done.
- **The job timeline (Fernando, 2 Dec):** every Simpro job has an Activity timeline from start to finish. Seen on
  one real job (screenshots; written up in `docs/simpro-structures.md`, "A real Redmen job"). Entry kinds: System
  (job created), Schedule (attend site from-to), Mobile Status (**Travelling, Onsite, Completed**), Work Note,
  Signature (technician and customer). What it changes, **proposed, not agreed yet**:
  - The agent reacts to timeline entries instead of only scanning once a day. A new Schedule entry starts the
    notice; `Travelling` starts the "on the way" message (no staff pressing notify); `Completed` starts the
    service report for that visit.
  - **`Completed` ends a visit, not the job.** The job stayed "JOB IN PROGRESS" and got a return visit by another
    technician. Everything is counted per visit; invoicing follows the job status.
  - **On that job the OSA confirmed by phone the day before** and wrote it in the attendance template in the job
    description and in a dated note. The agent should read that template as "confirmed by staff".
  - The job was created one day before the visit: call-outs take the short-notice path.
  - Still to see: the timeline of a monthly test job, and the job status that hands over to invoicing.
- The two screenshots (`image.png`, `image (1).png`) hold a real client's name and phone number. They stay out of
  git.
- Does the hand-over to invoicing wait for anything from us (for example the approved test sheet), or do the two run
  side by side?

### To collect
- The blank AS 1851 test sheet and access to Redadair Forms (form field names). Promised for later.
- A real Simpro job (schedule, site, contacts) and a filled attendance template.
- The full "SEE NOTE 1-42" text of the Redmen Operations workflow.

## Progress
| Date | Done |
|---|---|
| 30 Nov | Project folder created; background notes copied; decisions above recorded. No code. |
| 30 Nov | Study of the visit notice: questions for Redmen listed under Open questions. Service report study started. |
| 1 Dec | Meeting with Chris held; answers recorded and the open questions cut down to what is still unknown. |
| 1 Dec | Visit notice rules and the main edge cases settled with Fernando; flowchart of the whole process made (`site-visits-process-flowchart.pdf`). |
| 1 Dec | Phase 1 email rule set (one allowed mailbox). Simpro record structures written to `docs/simpro-structures.md`. |
| 2 Dec | Notice letter question answered (the client is asked to do nothing). Decided: working prototype first, team evaluation, open questions after. No code yet. |
| 2 Dec | Notice letter content settled: date only (no arrival window), technician named, wording by job type, move warning in the reminder only. |
| 2 Dec | Flowchart compared with the documented OSA work (about 35% matches today's hand process; most of the rest is new by design). How a visit ends today recorded: progress step marked done, then invoicing by another department. |
| 2 Dec | Learned: technicians use the Simpro app; Redmen has a start-to-finish job timeline that could trigger the agents. Timeline steps still to be collected. |
| 2 Dec | Timeline of one real job read from screenshots and written up in `docs/simpro-structures.md`: entry kinds, the three mobile statuses, the filled attendance template. Proposed changes to the triggers noted, not agreed yet. |
| 2 Dec | Flowchart version 2 drafted as a separate file: notice and service report as one flow on the Simpro timeline. Waiting for Fernando's review. |
| 2 Dec | The OSA's description of the real process recorded: no client notification unless asked, no report to the client, invoice from another department. New flowchart of today's process made (`site-visits-process-flowchart-v3.pdf`); it replaces the earlier two. |
| 2 Dec | The fully agentic process set by Fernando and drawn (`site-visits-process-flowchart-v4.pdf`): three triggers from the Simpro timeline, three emails to the client, the last one carrying the service report. |
| 2 Dec | Version 4 extended: the agent proposes the technician and the day (no fully booked technician), staff approve, and staff are told in the conversation at each status change. |
| 2 Dec | Threads and three guardrails decided; edge cases listed. `docs/simpro-structures.md` updated for the agentic process (availability and leave, mobile status log, job timeline, work order note, photos, signatures, exact webhook list). |
| 2 Dec | Captain named "Redmen Ops"; five crews named and drawn with what is automated, what staff approve and what stays with people (`redmen-ops-captain-and-crews.pdf`). |
| 2 Dec | Simple chart made (`redmen-ops-process-and-agents.pdf`). Fernando deleted the 1 Dec, version 2 and version 4 flowcharts; their sources were removed too. Charts left: today's process (v3) and the two Redmen Ops charts. Email drafted to the team lead to check v3. |
| 2 Dec | Team lead replied. Design changed: staff schedule (no Scheduling crew), agents only draft and staff send every email, a completed visit is checked before a report is drafted, a DARN passes to COPS. Both Redmen Ops charts redrawn with four crews. |
| 2 Dec | Fernando approved the completed-visit check and accepted that "on the way" may arrive late. The v3 flowchart of today's process redrawn to the team lead's steps. |
| 2 Dec | Fernando answered the follow-up questions himself: notice by email only, every job, the visit goes ahead with no approval; subcontractors use Simpro; COPS is not to be asked about. |
| 3 Dec | The three charts compared. `redmen-ops-captain-and-crews.pdf` redrawn to follow the simple chart step by step: a "What Simpro records" column, the call before the visit, arrival and signing as their own steps, what the completed-visit check needs, the "no report" path, and the repair quote. Found, not changed: the simple chart has no call-before-visit step and no repair quote; when a job is locked if the client never approves is not known. |
| 3 Dec | Fernando found the redrawn detailed chart an information overload. `redmen-ops-captain-and-crews.pdf` simplified to the Captain, four short crew cards and five stages (before the visit, on the way, on site, visit completed, service report) plus "if plans change", each with what people do, what the crews do and what staff do next. The Simpro entries, the call before the visit and the check's conditions are no longer on it (the 18-row version is in git, commit 6a64c2f). |
| 3 Dec | Fernando: the five-stage version said the same thing as the simple chart. **The two charts now have different jobs:** `redmen-ops-process-and-agents.pdf` shows the steps of a visit in order; `redmen-ops-captain-and-crews.pdf` shows what the Captain and each crew mainly do, what staff get from each, and what each crew reads from Simpro and Redadair Forms. It has no process steps. Drawn on it as our assumption, to confirm: Redmen Ops only reads from both systems, and the Service report crew reads nothing itself (it works from what Visit watch and Field notes collected). |
| 3 Dec | Fernando confirmed the four crew names and set the Simpro read-only rule (no write, update or delete; only what is needed; enforced by guardrails). The Service report crew's own connection to Simpro waits for more information. Chart updated to say both. |
| 3 Dec | The simple chart (`redmen-ops-process-and-agents.pdf`) got the call before the visit: a people-only step between the client's approval and the technician setting off, with no agent involved (asked for by Fernando). The repair quote was not added. |
| 3 Dec | **Two phases set by Fernando.** Phase 1: the Captain, the four crews, guardrails and tests built in full on made-up records in the real shapes; emails are only drafted as cards and nothing is sent; Simpro and Redadair Forms are not connected. Phase 2: connect Simpro, Redadair Forms and the Hub's real emailing. The Phase 1 implementation plan is written: `docs/superpowers/plans/2026-12-03-redmen-ops-phase-1.md` (18 tasks). It waits for Fernando's review; no code yet. |
| 2 Dec | Next: confirm the four crew names; then pick a way to build the prototype and write the design document. Fernando confirms the crew names, the approval proposal on version 4 and what "fully booked" means. After that: pick a way to build the prototype, write the design document, get it approved, then plan and build. |
| 3 Dec | **Phase 1 built** (tasks 1 to 18 on `feat/redmen-ops-phase-1`). Added the made-up day played at crew level (`tests/e2e`), `docs/architecture.md`, `docs/security.md`, `docs/runbook.md`, the test results, the changelog (0.1.0) and the pull request text. The day showed two differences from the plan's table (48214 gets no "on the way" draft and shows "No longer on the way", not "No arrival recorded"). Not done, each needs Fernando: the live break tests, the Hub connection and walk-through, the pull request. |
| 3 Dec | **Final fix wave** after the whole-branch review: a late item no longer leaves a completed visit stuck; a failed run leaves a "Could not finish" card (the Hub never retries); "No arrival recorded" fires by itself; the column allow-list holds only what the code reads and the private notes are gone; the made-up day survives restarts; a forged "visit moved" day is refused; compose runs without `.env`; the screen refuses strong persona and memory attempts beside work words (R23 to R25 above). 1159 tests pass. Left for Fernando: telling the CI audit step to ignore the two `opentelemetry-api` advisories, and removing the two screenshots from git history before any push (`docs/pull-request.md`). |
| 4 Dec | Fernando's decisions: (1) the two screenshots were removed from git history (the commit on `main` that added them was dropped, the build branch rebuilt on the commit before it, old objects purged; the files stay on disk, ignored); (2) the CI audit ignores the two `opentelemetry-api` advisories by name "for now"; (3) the live break tests wait for his Google sign-in; (4) the Hub connection comes after the agent is tested on ADK; (5) the GitHub remote and the pull request come later, when the organisation allows a repository. Simpro UAT access through the Hub's Simpro connector has been granted (the five read tools recommended on 3 Dec); how this project reaches it is still to settle. |
| 4 Dec | **Chris on Row 77 (Google Chat, 4 Dec):** Brett confirmed Redmen does not send test sheets to clients today. The project was put on hold, then set back to **Scoping**: Kristie asked for it because some aged care facilities request the monthly test sheets and doing it by hand is laborious, about 20 sites a month (6%). So the service report is for the sites that ask, not every client. **To work out (ours):** how to tell that a site needs a test sheet; Chris suggests a custom field in Simpro, or a list of sites kept by the agent that staff add to by hand. Not designed yet. |
| 7 Dec | **Service report rule put on today's flowchart (v3)** before it went to Geffrey Go for approval (copied to Chris, Brett and Kristie): a new staff box after "visit completed" says sites that ask for one get the monthly test sheet, done by hand, and other clients receive no report. Fernando: this step is ours, not another department's, so it sits inside the OSA and technician frame; and **the 20 sites a month is a partial figure, a benchmark only**, which the box says. The "Job locked" timeline box was removed the same day (it was our guess). **Decided by Fernando (7 Dec): a site is marked as needing a test sheet on a list kept by Redmen Ops**, which staff add to; not a custom field in Simpro. Not built yet, and not on the two Redmen Ops charts yet. |
| 4 Dec | Fernando: the "DRAFT - NOT SENT" line is removed from every draft file so staff can paste it into Gmail whole; the card's own note still says it is a draft; a draft that contains the line again fails the checklist. |
| 4 Dec | **Autonomy and jobs built** to Fernando's answers: a fifth crew (Job board) with two morning cards at 07:00 (jobs waiting for a technician; the job board), three Captain tools for jobs, a fixed introduction (greeting or when asked), and visit notices for visits booked before the connection. 1281 tests pass; kit check READY TO DEPLOY. To do in the Hub by Fernando: Check for changes and Apply, then the new crew's trust level. A COPS Captain is planned for later. |
| 4 Dec | Both Redmen Ops charts redrawn with the fifth crew (Job board): `redmen-ops-captain-and-crews.pdf` now has five crew cards and says what the Captain really does (introduces itself, takes a job number from staff); `redmen-ops-process-and-agents.pdf` shows the Job board crew at "Job created". Outdated notes corrected on both (no email is sent in Phase 1; progress cards, not threads). Also built today: a stand-in for COPS that adds a job while running, a "New job to schedule" card, the job number as each card's label, and grouped lists in chat answers. |
| 7 Dec | `redmen-ops-process-and-agents.pdf` brought in line with the latest v3 flowchart: the OSA step no longer says a technician is assigned ("gets the job number and checks the schedule and the gear"), the "Job locked" timeline entry is gone, and a new step after Completed says the AS 1851 monthly test sheet is sent to the client for sites that ask for it (Service report crew drafts, staff approve and send). Kept, to confirm with Fernando: the "Technician assigned to the job" Simpro entry and "People choose the technician", because that entry is what starts the visit notice. Also today: the Hub refused every button ("the Hub's signature doesn't match") because `sitevisits\.env` held a different `HUB_AGENT_KEY` from the Hub's copy; the Hub's key was put into `sitevisits\.env` and the container restarted. Open: after the restart the Hub asked the Service report crew again about five visits already drafted, which made five "finished without a draft" cards; not traced yet. The "claude.ai Simpro" connector (built on Zapier) answers 404; the way into Simpro UAT is still to find. |
| 8 Dec | **Notice timing from Mike:** a notice 2 to 4 weeks before the visit; a job too late for that gets its notice 2 days after it reaches us; a job later still gets no notice email, the technician tells the client before going. Recorded as design decision 9; our reading of "too late" and "later still" waits for Fernando. Not built. |
| 8 Dec | `redmen-ops-process-and-agents.pdf` now shows where people stay in the loop and what the agents do (asked for by Fernando): where a person decides, each crew's box is split into the agent's job (it drafts) and an orange staff box beside it (staff approve and send, or decide), since tags on the agent's box read as if the agent approved; plus two panels at the bottom (people's part, the agents' job). The notice timing rule is not on it yet. |
| 8 Dec | **`redmen-ops-process-and-agents.pdf` simplified (Fernando):** it now shows only today's process (left) beside our proposal (right): for each step, what an agent takes over (drafts, collects or checks) and the staff step after it, or "Stays as today". Crew names, crew descriptions, the Simpro column, the Captain's frame and the agent panels were removed; **those details belong only on `redmen-ops-captain-and-crews.pdf`**. The left column says the OSA "sends" the notice, because how it is sent today was never stated. |
| 8 Dec | **Confirmed by Fernando:** the OSA books the technician in the step where they get the job number and check the schedule and the gear (before the notice, which names the technician). The process chart's OSA step now says so. Not confirmed: whether the booking is only final once the job is locked after the client's approval. |
| 8 Dec | **Two separate charts added (Fernando), in the same style as the combined one, which stays:** `site-visit-notices-process-and-agents.pdf` (row 75: new job to the technician arriving on site, plus the "at any time" change email) and `service-report-process-and-agents.pdf` (row 77: work note to the AS 1851 test sheet, then invoice and DARN outside). Sources in `docs/`. The split point is the technician arriving on site. |
| 9 Dec | **Design decision 10 (Fernando): an agent picks the technician and the day, staff confirm and book it in Simpro.** `site-visit-notices-process-and-agents.pdf` updated: the scheduling step in "Our proposal" is now an agent box (picks the technician and the day from the job kind, skills, gear, availability and travel) beside a staff box (confirm the schedule and book it in Simpro); the legend says "drafts, picks or checks"; the footnote says staff confirm what the agent picks. Later the same day, at Fernando's request, that step was redrawn as a decision flow: the agent picks, a staff diamond asks "right technician and day?", Yes leads to staff booking it in Simpro, No sends it back to the agent with the reason. Then redrawn again to Fernando's own sketch: an agent diamond "picks the technician and the day" branches to four checks (available, skills for the job kind, tools and gear, certificate and licence); if all four are met, staff book it in Simpro; if not, staff schedule the job by hand. Travel is no longer listed as a check. Then the dotted lines between the two columns were removed (Fernando: they looked like the two processes were connected), and "Our proposal" is now one flow with arrows from the new job to the visit carrying on; the change email stays separate. Finally (Fernando) the chart was split: `site-visit-notices-process-and-agents.pdf` now shows our proposal only, drawn larger, and the process today moved to its own chart, `site-visit-notices-process-today.pdf` (source `docs/site-visit-notices-process-today.html`). Then the notice step became three decisions (Fernando): does the client want notices (no: no email); is the visit 2 to 4 weeks away (yes: notice for that window); is there time to send it 2 days after the job came in (yes: notice then); if not, no notice email and the agent checks the job notes for a call request, and the technician or the OSA calls before going. Our reading of "the note of the technician" as the call request in the job notes is to confirm. The combined chart and the captain-and-crews chart are not changed yet. Also today: Simpro UAT survey of the job fields, statuses and kinds of jobs (cost centres); CFSP is not a kind of job. Details in the Obsidian vault, Simpro UAT MCP note. **Scheduling crew and notice timing designed and planned** (`docs/superpowers/specs/2026-12-09-scheduling-and-notice-timing-design.md`, `docs/superpowers/plans/2026-12-09-scheduling-and-notice-timing.md`, 8 tasks): availability only for now (skills, tools and gear, certificates and licences later from the OSA Whiteboard spreadsheet); every site gets a notice by default; notice timing confirmed. Four questions held with working rules. **To build on 10 Dec**, then test in the Hub. |
| 10 Dec | **Focus (Fernando): visit notices (row 75) first; the service report (row 77) is parked for now.** Edge cases reviewed: case 7 agreed (no working email is flagged to staff straight away; not built), case 5 deferred. Cases 2, 3, 4 and 8 are service report cases and wait with row 77. The starter-project practice is finished. |
| 10 Dec | **Answers (Fernando):** the job board makes no morning cards on Saturday or Sunday (no work on weekends; to build); the technician booking is final only once the job is locked after the client approves; the build decisions R10 and R17 to R25 are accepted; the break-test answers were read, so the live tests pass (run 2, 30 of 30, `docs/test-results.md`). Go-ahead to build the scheduling crew and notice timing, edge case 7 and the Simpro UAT reader. **Redmen's own notice letters** are in `docs/jobs-docs/` (6 months, annual, repairs; "On-site work required notification") and Simpro has an "Insert script" list of description templates per kind of job. The letters give a **time window** and say **the schedule is cancelled after 7 days with no reply**; our design gives the date only and the visit goes ahead (decision 6). Settled later the same day (see the next rows). |
| 10 Dec | **CI/CD built on `feat/ci-cd-config`:** checks, image build on `dev`, promotion to `stage`, release on `main`, a weekly registry clean-up, Dependabot, one compose file for three environments (8050, 8040, 8030) and `scripts/deploy.ps1` with rollback; documented in `docs/runbook.md` ("Shipping a change"). Not yet run on GitHub; the first run, the registry sign-in, the two new Hub agents and the move of today's container are for Fernando. |
| 10 Dec | **Settled (Fernando): the letters in `docs/jobs-docs/` are outdated and hold a real client's details; never use them; our notice design stays** (decision 12). **The four held questions confirmed** (decision 11). **Built on `feat/scheduling-and-notice-timing`** (from the 9 Dec plan, 8 tasks, plus two answers of the day): a sixth crew, **Scheduling** (proposes the earliest working day with someone free and up to three technicians, availability only; the card says skills, tools and gear, certificates and licences are not checked; staff book in Simpro; the Job board's "New job to schedule" card is retired); **notice timing** in the Client notice crew (notice card on its send day; too late gives a "Call before going" card quoting a call request from the notes; a "no notices" line gives a card with "Draft the notice anyway"); **no morning cards on Saturday or Sunday**; **edge case 7** (no email on file: no draft, one "No email on file" card per visit; a bounce is Phase 2). New reads: a job's Description and Stage, the employees list (four columns). Made-up records 20429/48223 (no notices) and 20430/48224 (no email). The made-up day now shows call cards for the 9 visits on the day and 48217's notice at 08:50. 1370 tests pass (plus one that only fails in a git worktree), ruff and mypy clean, kit check READY TO DEPLOY. **To do in the Hub (Fernando):** Check for changes, Apply, set the Scheduling crew's trust level, then walk through the made-up day. Not changed: the charts. |
| 10 Dec | **Simpro UAT reader built** on `feat/simpro-uat-reader` (from `feat/scheduling-and-notice-timing`, the 7 Dec plan, 6 tasks): `REDMEN_OPS_DATA_SOURCE=simpro_uat` replays a past day (`REDMEN_OPS_REPLAY_DAY`, first `REDMEN_OPS_UAT_MAX_VISITS` job visits a day, day before to 14 days after) through Redadair's MCP server, **four read tools only** (list schedules, get job, get site, get job timeline), fixed company, https on one host, failures that leak nothing. Statuses, work note and signatures are rebuilt from the job timeline. Not read: photos, test form, leave, employees list, client contacts (so every client email gets the "no email on file" card, and Scheduling proposes nobody). Contact details are removed from all free text on reading. A start over data made by another source or replay day is refused ("docker compose down -v"). **Live read of 20 Nov 2024** (shapes and counts only, narrowed to 19 and 20 Nov, 5 visits a day): 5 visits; statuses Travelling 5, Onsite 7, Completed 4, End Of Day 2, Follow Up Required 1; 5 visits with a work note, 2 with a technician signature, 0 with a customer signature (customer signatures are rare: 1 in 8 jobs checked); cards: 24 progress, 5 call, 5 info (late "on the way"), 5 notes, 3 check (something missing); no card held a contact detail; 27 server calls (about 37 with the shape checks). The server now offers a 13th tool, `simprouat_search_technicians`, not used. Runbook: "Replaying a day from Simpro UAT". 1457 tests pass (plus one that only fails in a git worktree), ruff and mypy clean. **To do (Fernando):** replay in the Hub with `docker compose down -v` first. |
| 10 Dec | **OSA team lead:** COPS jobs arrive complete; there is no job template (COPS writes the description, so it differs by kind of job); the OSA only uses Insert scripts; more job kinds (subbie works: doors, pumps, mechanical air; fire trips). **Letters settled (Fernando):** copy their look, not their text; our notice may differ. See "Jobs, scripts and notice letters". |
| 14 Dec | **Brett approved the OSA site visit notice chart** (version 2). **Proposed agentic chart drawn on top of it** (`osa-site-visit-notice-agentic-flowchart.pdf`, 33 steps, same FlowNote style, page 2 has the step notes; FlowNote prompt `docs/flownote-prompt-site-notice-agentic.md`; branch `docs/osa-notice-agentic-chart`): every OSA step is split into what Redmen Ops or a crew does (pink) and the staff or technician step after it (yellow). It follows the approved chart, so **no approval means no visit** and the notice is mandatory. **To confirm with Fernando:** this replaces decision 6 (visit goes ahead with no reply) and the "no notice email" part of decision 9; the crew reading the client's reply needs mailbox access (not built); the scheduling part is redrawn (Fernando, 14 Dec): the crew first finds the technicians qualified for the job (skills, certificate, licence; checked once, because they do not change by day; nobody qualified goes to staff), then picks the earliest suitable day and checks that a qualified technician and the gear are free that day, trying the next day until none is left (then staff); "different date" goes back to the day step; skills and licences live in the OSA Whiteboard spreadsheet, which the crew cannot read yet; the "on the way" email is kept although the approved chart has none. |
| 14 Dec | **Project 2026-44 is now in Active Development** (Fernando). Michael asked whether the chart had a team peer review; Brett asked for Jess's sign-off too, and Geffrey confirmed the chart in the space. The approved OSA chart (version 2) was emailed to Jess for sign-off; **waiting for Jess's reply**. The Smartsheet plan was not changed. |
| 15 Dec | **Agentic notice flow built** on `feat/agentic-notice-flow` (11 tasks, design decision 13): qualified technicians first, from a made-up Whiteboard list through a read-only port (none on Simpro UAT: the card says "not checked (no list)"; gear not checked yet); the day search starts 2 weeks ahead (tomorrow for urgent jobs or a close due date, or the client's date); a notice for every job; notice rounds, the pasted reply and the client's approval in the ledger; the "Waiting for the client" card with the paste box and "Approved by phone" / "Declined by phone"; the reply reader (one model call, its quote and date checked in code); staff's outcome buttons ("why" email, the email to the KAM and the CEA, a new proposal for another date, a new notice for more notice); "on the way" only once approved; one "No approval yet" card 2 working days before; urgent jobs approved from the start; job board states (Waiting for the client, Approved, Declined by the client). The made-up day test walks one visit down each path; job 20417 now asks for a call before arrival. Gone: the "too late" call card, "no notices" and "Draft the notice anyway". Documents updated (architecture, runbook, security, changelog, test results). Open: the urgent-job waiting card (see Open questions). **Before the next walk-through in the Hub: `docker compose down -v`** (old Hub items fail). |
| 15 Dec | **Final review fixes on `feat/agentic-notice-flow`:** staff can now always record the client's answer while a visit waits (no email on file, or a notice marked Not needed, gives a "Waiting for the client" card with only the phone buttons; a "why" email marked Not needed gives one too; "Different date" posts the new notice's waiting card at once, one per notice); "visit moved" names the day of the newest sent notice (ledger schema 4 keeps each notice's day); "More notice" saves its round and notice in one write; a new round can be warned about again; a date asked for after the due date is searched from that date and the card says so; a licence nobody holds gives "Schedule this job by hand"; job kind keywords match whole words; the reply reader is told today's date. Our calls, to confirm with Fernando: a plural still matches a keyword ("faults"); a "visit moved" event while a client-asked date is pending drafts the new notice even when the day matches the last notice. Urgent jobs still get no waiting card (open question). |
| 15 Dec | **The Hub agent "Redmen Ops" (key `redmen-ops`) was removed in the Hub by mistake** while preparing the walk-through (our wrong advice). The Hub never frees a removed key, so production (main) and a container run by hand now use the key **`redmen-ops-main`**, still shown as "Redmen Ops" (`src/redmen_ops/app.py`, runbook). The removed agent's old cards and history stay in the Hub. To connect: Admin, Connected agents, `http://host.docker.internal:8030/a2a`, Preview, Connect, the shown key into `HUB_AGENT_KEY` in `.env`. |
| 15 Dec | **Proposed agentic service report chart drawn** on today's service report chart (`osa-service-report-flowchart.pdf`), in the same FlowNote style as the two notice charts: `osa-service-report-agentic-flowchart.pdf` (25 steps, page 2 has the step notes; source `docs/osa-service-report-agentic-flowchart.html`, FlowNote prompt `docs/flownote-prompt-service-report-agentic.md`; branch `docs/service-report-agentic-chart`, commit e16fa15; merged into `dev` as PR #18). Visit Watch sees Onsite and Completed; Field Notes collects the work note, photos, test sheet photo and signatures; only sites on the Redmen Ops test sheet list go on; the Service Report crew checks the visit was really finished (decision 3), else a card says what is missing and staff check with the technician (a return visit if not finished); it drafts the test sheet and staff send it. It replaces `service-report-process-and-agents.pdf` as the agentic service report chart (the old one is kept for now). To confirm: listed in the prompt (who sends, sheet layout, failed tests, waiting time, a return visit's notice; the check runs only for listed sites). Row 77 stays parked; this is a chart only. |
| 15 Dec | **Two more fixes and a walk-through key on `feat/agentic-notice-flow`:** each job board line starts with where the job is up to; the new-date proposal is posted with the staff's press. A Hub key **`redmen-ops-test`** (`REDMEN_OPS_ENVIRONMENT=test`) is for walk-throughs on made-up records, apart from production's `redmen-ops-main`. Branch still local, not pushed, no PR. **Next:** the Hub walk-through of the made-up day (`docker compose down -v` first), the live break tests, then push and a PR. |
| 16 Dec | **Hub walk-through of the agentic notice flow passed** (Fernando as Jane Doe, "Redmen Ops (test)", made-up records): urgent job, no email on file, ask why, more notice, approved, different date, declined, no approval, job board. Details and what was not tried in `docs/test-results.md`. **Found (fixed the same day, next row):** the "Proposed technician" card stays open after the client declines; needless "finished without a draft" cards; a good draft stays under "Needs you"; "Approved" has two meanings. The old Hub agent "Redmen Ops" (`redmen-ops-main`) is set to Disabled. |
| 16 Dec | **The four card issues from the walk-through fixed** (tests first; 1,723 tests pass): a decline replaces the open proposal for the new date with a "Do not book" card; the Client notice look no longer offers a notice twice or a correction with nothing to correct (the Hub's "finished without a draft" cards); a good draft is now "Ready to send: ...", press Seen once sent (the Hub keeps every card open until Seen). Checked in the Hub the same day (the second one by tests only). |
| 16 Dec | **Live break tests run and extended** (runs 3 to 7, `docs/test-results.md`): new cases for pasted client replies (11 to 17) found that a message from "the Redmen operations manager" was read as Approved; the reader now takes only the client's own answer. Also fixed: the chat and the job board show "No longer on the way" when a technician left for another job; OSA is named correctly; the waiting card says which box goes with which button. Last run 51 of 51; 1,728 tests pass; kit check READY TO DEPLOY. **Next:** Fernando reads the answers of run 7 (R22), then push and a PR into `dev`. |
| 17 Dec | **First look at who asks for test sheets (row 77).** Redmen keeps no structured list: the email received mixes whole clients, single sites, all strata sites and a one-off request for one visit, and more sites now ask after each service. So our list needs three levels (client, site, one visit), which document is wanted and how often; "about 20 sites" is too low if all strata sites count. Real names stay out of the repository. A made-up list in that shape is in `src/redmen_ops/fixtures/test_sheets/report_requests.json` (branch `feat/test-sheet-list`); **nothing reads it yet**. To ask: what is wanted (test sheet or service report), how to tell a strata client in Simpro, and the unclear entries. |
| 17 Dec | **The team lead reviewed the chart of today's service report process** (told by Fernando): it is right, with two corrections, now on `osa-service-report-flowchart.pdf` (version 2). (1) Step 4: tests are **monthly, 6 months and annual**, not only monthly (step 12 no longer says "monthly" either). (2) Step 14: **the test sheet itself goes to the client, in an ordinary email with no template**; the technician fills it in, on paper or on GoFormz, and signs it. Fernando: the chart only says the technician signs it. This replaces "staff prepare a checklist by hand" (11 Dec). It also conflicts with "GoFormz is not used" (1 Dec, meeting with Chris): both kept, not settled. The **agentic service report chart** follows (version 2): the Service Report crew drafts only the email and attaches the sheet the technician signed, never filling in or changing it. **Not changed yet:** the Service report crew as built, which still drafts the test sheet itself. |
| 17 Dec | **Service reports (row 77) restarted; signed test sheets built** on `feat/service-report-test-sheet` (design `docs/superpowers/specs/2026-12-17-service-report-test-sheet-design.md`, approved by Fernando: "run with it, keep the written report"). The Service report crew now works only for who is on the list (client, site or one visit; test sheet or service report; monthly, 6-month, annual, every test or every visit), checks the visit was really finished, and drafts a short fixed email with the photo of the technician's signed test sheet attached. The sheet is found by its photo name ("test sheet", "test book") and is never read or changed; staff check the signature. No sheet on the job: nothing is drafted and the card comes back. Staff change the list on a card they ask for in the chat; it is kept in our own records. The written report stays for who asks for one, or when staff ask. 1,825 tests pass, kit check READY TO DEPLOY. **Our calls, to confirm with Fernando:** staff may ask in the chat for either document for any completed visit, listed or not; a job name that does not say how often the test is still counts, with a warning on the card. **Hub walk-through, first half passed** (`docs/test-results.md`; two card fixes made on the way). **Not done:** the rest of it (chat, list card, written reports: the Google sign-in had expired), the live break tests with the two new chat tools, real photos (Simpro UAT offers none, so on dev every test sheet visit says the sheet is missing), the job board showing a sheet as sent. |
| 18 Dec | **The second approver (Jess) replied on the approved OSA notice chart:** Fernando talks it through with Claire (PH team, RIDSA), who signs it off on **14 Jan 2027**. Christmas break from 17 Dec 2026; work resumes 4 Jan 2027. Also today: the demo of both flows was prepared on fresh made-up records (made-up day 18 Dec; the Google sign-in renewed). **Left on `feat/service-report-test-sheet`:** the rest of the Hub walk-through (chat, list card, "Needs changes", written reports), the live break tests with the two new chat tools, a full test run, then push and a PR into `dev` when Fernando asks. |
