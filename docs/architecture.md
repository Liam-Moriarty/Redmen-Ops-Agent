# Architecture

For a developer new to the project. Written on 2026-12-03 from the code as built (Phase 1), not from the plan.

## What Redmen Ops is

Redmen Ops follows each technician visit that Redmen books in Simpro, from the booking to the finished job. As things happen
(a technician is booked, sets off, arrives, writes a note, signs, is marked completed) it puts a card in front of office staff
in the company Hub, and for four kinds of client email and for the service report it attaches a draft. It **only drafts**: it
sends no email and writes nothing to Simpro or Redadair Forms; staff check each draft and send it by hand. In Phase 1 it reads
made-up records that have the same shapes as Simpro's, and a person can talk to it in the Hub chat (the Captain).

## How a status in Simpro becomes a card

```mermaid
flowchart TD
    S["Simpro / Redadair Forms<br/>(Phase 1: made-up records)"] --> P["Reader port<br/>SimproReader / FormsReader<br/>read methods only"]
    P --> E["Event detection<br/>watch/events.py<br/>assigned, travelling, onsite, notes, completed, moved, stopped, no arrival"]
    E --> L["Look (finder)<br/>find() of each crew, run by the Hub every 10 minutes<br/>one job reference per new event"]
    L --> C["Crew<br/>run(job): visit watch, client notice,<br/>field notes, service report"]
    C --> A["assemble_visit()<br/>one clean Visit: text cleaned, contact details dropped"]
    A --> K["Checklist<br/>completed-visit check, notice checklist, report checklist<br/>(the model, where used, only suggests)"]
    K --> D["Card<br/>cards.py: one place that redacts, then the kit's card()<br/>draft as a text file, facts, buttons"]
    D --> B["Staff button<br/>Draft is good / Needs changes / Not needed<br/>The visit is finished / Needs a return visit"]
    B --> N["Decision<br/>crew's on_decision: records it, may re-draft,<br/>posts a closing card. Nothing is sent."]
```

Step by step:

1. **Reader port.** `gateways/ports.py` lists what the service may ask of Simpro and Redadair Forms. Every method reads.
2. **Event detection.** `watch/events.py` turns the schedules, mobile statuses, work orders and signatures into events with two
   times each: when it happened and when Simpro had it. Cached for 30 seconds of clock time.
3. **Look.** The Hub calls each crew's `find()` about every 10 minutes (`look_minutes`). `find()` returns one job reference
   per event, such as `48213:on_the_way`. The Hub starts the crew once for each reference it has not seen before. Two rules
   of the Hub matter here: its **first look after connecting only notes what is already there and works none of it** (so the
   visits booked at that moment get no visit notice and no first progress card by themselves; this also prevents a flood on
   switch-on), and **a failed item is never started again** by a later look (the Hub marks an item seen when it queues the
   run, whatever the outcome). So a crew that fails posts one "Could not finish: <site>" card and staff ask the Captain,
   whose `ask_crew` sends a fresh reference (`48213:visit_notice`, `48213:service_report`, ...). The Hub starts at most 10
   new items per look, so `find_for` hands over the time-critical kinds first (set off, stopped, no arrival, moved), then
   the rest, each in the order the events happened.
4. **Crew.** `run(job)` reads the visit with `assemble_visit()`, which is the single place free text is cleaned and redacted.
5. **Checklist.** Plain code decides what a draft may say (`drafting/*_checklist.py`) and whether a completed visit is really
   finished (`domain/visit_check.py`).
6. **Card.** `cards.py` redacts every word again on its way to the Hub and attaches the draft as a file.
7. **Button and decision.** A press comes back to the crew's `on_decision`. Only the two drafting crews have one.

## The parts, and the one job of each

| Package | Its one job |
|---|---|
| `domain/` | The shapes of the data: Simpro records (`simpro_models.py`), the Redadair test form (`forms_models.py`, provisional), the `Visit` the crews see, the `JobRef` text that travels through a card button, and the completed-visit check |
| `gateways/` | Reading from the outside world: the three read-only ports (Simpro, Redadair Forms, the Whiteboard list), the made-up readers (`fixture_*.py`), `factory.py` that builds them on the hand-driven clock, and `read_only.py`, the guard every real HTTP reader must go through |
| `guardrails/` | Making text safe: `redact` (email and phone numbers), `untrusted` (clean a text, mark it as a record), `screen` and `callbacks` (the three guards of the Captain) |
| `store/` | The service's own memory: a SQLite ledger of claims (never draft the same email twice), drafts and their notice round, notice rounds, pasted client replies, the client's approval, visit decisions, collected notes and the first day each visit was seen |
| `rules/` | The working rules in one versioned file (`rules.v1.toml`): minutes before a status is stale, job kinds and their wording, what each needs |
| `watch/` | Reading visits: `assemble.py` builds one clean `Visit`; `events.py` finds what has happened; `notice_timing.py`, `approval.py` and `availability.py` are the pure rules of the notice day, the no-approval warning and the proposal |
| `drafting/` | Writing and checking text: the client email templates (the four notices, the "why" email, the email to the KAM and the CEA), the report skeleton, the two checklists, the review loop (the only place a model touches a draft) and the reply reader |
| `crews/` | The six crews: Job board (the jobs and the morning cards), Scheduling (proposes a technician and a day), Visit watch (progress cards), Client notice (the client emails on the notice timing, and the client's reply), Field notes (note, photos, signatures, form), Service report (check, then draft the test sheet email or the written report). `common.py` holds what the two drafting crews share |
| `captain/` | The one chat agent, "Redmen Ops", and its ten tools, none of which changes anything |
| `app.py`, `__main__.py` | Declares the Hub agent (Captain, crews, looks, `writes=[]`) and serves it over A2A; refuses to start without a key or with an API key |
| `cards.py`, `deps.py`, `settings.py`, `clock.py`, `logging_config.py` | Cards for the Hub; the shared readers, ledger, clock and rules; settings from the environment; the clock; redacting JSON logs |

`vendor/redadair_hub_agent/` is a copy of the Hub kit (version in `vendor/KIT_VERSION`). It is never edited.

## Who gets a test sheet or a service report (added 17 Dec 2026)

Design: `docs/superpowers/specs/2026-12-17-service-report-test-sheet-design.md`. The team lead's review of today's process
says the technician's own signed test sheet goes to the client in an ordinary email.

- **The list decides** (`watch/report_list.py`, pure). An entry covers a client, a site or one visit, names one document and
  says how often. How often a test is done is read from the job name ("monthly", "6 monthly", "annual"). The Service report
  look offers only the completed visits the list covers, so the Hub gets no empty runs for the others.
- **Where the list lives:** the ledger (`report_requests`), filled once from `gateways/fixture_report_list.py`. A Simpro UAT
  replay starts empty (`NoReportList`). A removed entry keeps its row, with who removed it.
- **Changing it:** the Captain's `show_report_list_card` asks the crew for the card `list-<visit>`; a button on it adds or
  removes an entry. The Captain itself changes nothing.
- **The test sheet** (`watch/test_sheet.py`): the photo on the job whose name holds a word from `[test_sheet] photo_words`. It is
  read through `SimproReader.get_photo`, put on the card unchanged, and never saved, logged or given to a model. A photo the
  Hub cannot show leaves the draft standing and tells staff to attach it from Simpro.
- **The email** (`drafting/test_sheet_email.py`) is fixed text. Its checklist refuses any word on how the test went.
- **Missing sheet:** the `check-<visit>` card. "The visit is finished" looks at the job again; while there is still no sheet the
  card comes back and nothing is decided.
- **The written report** is unchanged, for entries that ask for a service report or when staff ask in the chat.

Not built: reading the real photos (Phase 2 needs the file content route on `read_only.py`), GoFormz, and showing on the job
board that a sheet was sent.

## Jobs, the morning cards and the introduction (added 4 Dec 2026)

- **Job board crew** (`crews/job_board.py`, plain code, no model). `watch/jobs.py` builds one line per job from the list
  of jobs, the schedules (14 days back, 28 ahead) and the mobile statuses: a job is "waiting for a technician" until a
  real technician is booked on it, then it follows its current visit (today's, else the next, else the last).
  The crew takes three references: `board:<day>`, `to_schedule:<day>` and `job:<number>`. The day in a reference is
  never trusted; the card always shows the present state.
- **The morning cards.** The crew's look gives `to_schedule:<day>` and `board:<day>` once the clock passes `day_start`
  (07:00 Sydney, in the rules file). The Hub works each once, so each day has two cards: the jobs waiting for a
  technician, and the job board. The job board keeps one card id (`job-board`), so a newer board replaces the older.
- **By hand.** The Captain's `show_jobs_card` asks the crew for any of the three cards; `list_jobs` and `get_job`
  answer in the chat. Until a COPS Captain exists, this is how a job reaches Redmen Ops: staff give it the job number.
  Nothing records who handed a job over, and Simpro is not asked which OSA owns a job.
- **Visits booked earlier.** `client_notice.find` adds `<visit>:booked_earlier` for booked visits with no visit notice,
  from its second read on, but only those the first read offered (a visit due later has its own item, so no notice is
  offered twice). Nor does it offer a correction with nothing to correct: the Hub posts a card for a run without one (see `docs/runbook.md`, "What the Hub's looks do").
- **No morning cards on Saturday or Sunday** (no work on weekends, Fernando, 10 Dec 2026): the look gives the two
  morning items on `working_days` only (rules file, `[scheduling]`). Either card can still be asked for on any day.

## Scheduling crew, notice timing and the notes (added 10 Dec 2026)

Design: `docs/superpowers/specs/2026-12-09-scheduling-and-notice-timing-design.md`. The four questions held on 9 Dec
were answered by Fernando on 10 Dec: the rules below are confirmed, marked in the code as
`rule N (confirmed by Fernando, 10 Dec 2026)`.

> **Partly replaced on 15 Dec 2026** by the agentic notice flow (next section). Gone: the "too late" path and its
> "Call before going" card, the "no notices" line, its "No notice email" card and "Draft the notice anyway" (claims
> `no_notices` and `notices_wanted` are left in old ledgers and no longer read), and "availability only". Still as
> below: the waiting-job rule, the weekend rule, "visit moved" only after a notice, and edge case 7. The diagram and
> bullets below are kept as the 10 Dec record.

```mermaid
flowchart LR
    J["Job with no technician<br/>(stage Pending, issued in the last 14 days)"] --> S["Scheduling crew<br/>watch/availability.py"]
    S -->|someone free| P["Card: Proposed technician<br/>day + up to 3 technicians"]
    S -->|nobody free before the due date| H["Card: Schedule by hand"]
    P --> B["Staff book the visit in Simpro"]
    B --> N["Client notice look<br/>watch/notice_timing.py"]
    N -->|send day not come| W["Nothing yet"]
    N -->|send day| Q{"'No notices' line<br/>in the notes?"}
    N -->|too late| C["Card: Call before going<br/>(quotes a call request)"]
    Q -->|yes| X["Card: No notice email<br/>button: Draft the notice anyway"]
    Q -->|no| E{"Email on file?"}
    E -->|no| M["Card: No email on file<br/>(edge case 7)"]
    E -->|yes| D["Visit notice draft"]
```

- **Scheduling crew** (`crews/scheduling.py`, plain code, no model). Its look (`scheduling`) gives `schedule:<job>` for
  each job waiting for a technician (rule 2: stage `Pending`, issued in the last 14 days, no real technician booked),
  from its second read on. `watch/availability.py` proposes: working days from tomorrow to the due date (28 days ahead
  with none), an employee whose position holds "Technician" and is not archived, available when there is no absence
  that day and the booked job hours are below 8. The earliest day with someone free wins; up to three technicians,
  fewest hours first, then by name. Contractors are not proposed. The checks are a list (`CHECKS`): skills, tools and
  gear, and certificates and licences are added there later, from the OSA's Whiteboard spreadsheet. The card says what
  was and was not checked, and that staff book the visit in Simpro. One card per job (claim `schedule_proposal`). The
  Job board's "New job to schedule" card is retired: this card replaces it.
- **Notice timing** (`watch/notice_timing.py`, `plan_notice`): from the job's issued date and the visit day. More than 4
  weeks away: wait until 4 weeks before. 2 to 4 weeks: straight away. Under 2 weeks: 2 days after the job came in.
  Otherwise too late. Rule 1: a visit booked after its notice day is worked out from the day Redmen Ops first saw it
  booked (ledger table `booked_seen`): a notice if the visit is still at least 2 days away, else too late. Rule 4:
  calendar days; a send day on a Saturday or Sunday moves to the Monday if that is still before the visit. The look
  and the run share `client_notice.plan_for`, and the run checks the plan again.
- **New references**: `<visit>:call_ahead` (and `<visit>:call_earlier` for a visit booked before connecting).
- **The notes** (`watch/notes.py`): the site's public notes, then the job description, are read for a "no notices"
  line and a call request (phrase lists in the rules file), case-blind, one sentence, at most 200 characters quoted.
  A job's internal `Notes` and the site's `PrivateNotes` are never read.
- **Rule 3**: a "visit moved" email is drafted only when a visit notice was drafted for that visit, and a client with a
  "no notices" line gets no "on the way" or "visit moved" email either, unless staff pressed "Draft the notice anyway"
  (claim `notices_wanted`).
- **Edge case 7** (agreed 10 Dec 2026): when a visit notice, "on the way" or "visit moved" email would be drafted and
  there is no email address on file for the contact, nothing is drafted and one card per visit (`no-email-<visit>`,
  claim `no_email`) tells staff to phone the client or fix the address and ask again. The email's own claim is given
  back, so asking again drafts it once the address is in Simpro. A bounce cannot happen in Phase 1: Phase 2.
- **New reads**: a job's `Description` and `Stage`, and the employees list (`/employees/`, columns `ID`, `Name`,
  `Position`, `Archived` only; model `Employee`, no contact details).
- **The introduction** (`captain/intro.py`) is fixed text returned by the callback `introduce`, which runs after the
  screen and before the model: on a first message that is only a greeting, and on a short "who are you" or
  "what can you do" at any time. Everything else goes to the model as before.

## The agentic notice flow (added 15 Dec 2026)

Design: `docs/superpowers/specs/2026-12-14-agentic-notice-flow-design.md` (`CLAUDE.md`, design decision 13). Redmen
Ops follows the proposed agentic chart: qualified technicians first, a notice for every job, the client's reply pasted
on a card and read by the crew, staff choosing the outcome, and no approval meaning no visit. Urgent jobs are exempt.

```mermaid
flowchart TD
    J["Job waiting for a technician"] --> Q["Scheduling crew<br/>qualified (Whiteboard list), then free, day by day"]
    Q -->|nobody qualified| H1["Card: Schedule this job by hand"]
    Q -->|a day found| P["Card: Proposed technician"]
    P --> B["Staff book the visit in Simpro"]
    B --> N["Client notice crew<br/>notice 4 weeks before, or straight away"]
    N --> D["Visit notice draft<br/>staff press Draft is good once sent"]
    D -->|urgent job| A["Approved from the start"]
    D --> W["Card: Waiting for the client<br/>Client replied (paste box) / Approved by phone / Declined by phone"]
    W -->|pasted| R["Reply reader: one model call, checked in code<br/>Card: The client replied"]
    R -->|Approved| A
    R -->|Not approved, ask why| Y["'Why' email draft, then a new waiting card"]
    R -->|Declined| X["Email to the KAM and the CEA<br/>state: declined"]
    R -->|Different date| S["Scheduling crew proposes from that date<br/>once booked: a new notice, new round"]
    R -->|More notice| M["New notice for the same day, new round"]
    R -->|Not clear| W
    A --> L["Card: Approved: lock the job in Simpro<br/>+ Call before going if the notes ask"]
    A --> O["'On the way' drafted when the technician sets off"]
    W -->|still waiting 2 working days before| G["Card: No approval yet (once per visit)"]
```

**The Whiteboard port.** `gateways/ports.py` gains `QualificationsReader` with one read, `list_qualifications()`:
one row per technician by Simpro staff id (`domain/whiteboard_models.py`), skills as TRUE/FALSE columns, and
certificates and licences with an expiry date. `gateways/fixture_whiteboard.py` has two readers: `FixtureWhiteboard`
reads the made-up `fixtures/whiteboard/qualifications.json`; `NoWhiteboard` answers `None` ("no list") and is what a
Simpro UAT replay uses. `factory.py` picks one with the Simpro reader; `deps.whiteboard` holds it.

**The Scheduling crew** (`watch/availability.py`, `propose`). Each job kind in the rules file names its `skills` and
`licences` (empty for `general`). With a list, the technicians missing a skill, or a licence (absent, or run out before
the first day tried), are dropped once, before any day; nobody left gives "Schedule this job by hand" with what was
looked for. Then day by day from `first_day`: 2 weeks
ahead (`[notice] window_min_days`), or tomorrow for an urgent job or a due date closer than that, or the date the
client asked for; working days only, up to the due date (or `days_ahead_without_due`). A date asked for after the due
date is searched for `days_ahead_without_due` days from that date (`Proposal.after_due`), and the card says "The date
asked for is after the due date". On each day a technician must
hold every licence unexpired that day and pass `CHECKS` (no absence, booked hours below a full day). The gear hook
(`no_gear_record`) answers "not checked" and never blocks. With no list (`None`) the crew falls back to availability
and the card says "Skills, certificate and licence: not checked (no list)"; it never says nobody qualifies because the
list is missing. A second reference, `reschedule:<job>:<date>`, comes from the Client notice crew when staff press
"Different date"; it needs no claim, and its card adds "For a new date the client asked for".

**Notice timing** (`watch/notice_timing.py`). More than 4 weeks away: wait until the visit is 4 weeks away (`WAIT`).
4 weeks or less: straight away (`SEND`), a weekend send day moved to the Monday when that is still before the visit.
The visit day reached: `PASSED`, no notice. There is no "too late" and no "no notices" path.

**Rounds and the approval state** (`store/ledger.py`, schema 4). A visit's first notice is round 1. "More notice" and
"Different date" start a new round (table `notice_rounds`, with its reason); drafts carry a `round` column. Pasted
replies are kept per round (table `replies`, the redacted text and the checked reason), and a round's reply is answered
once (table `reply_answers`). Table `approvals` holds one state per visit: `waiting`, `approved` or `declined`, who
pressed it and when. Claim kinds stay per visit and kind; a round is never a digit in a kind. Since schema 4 a draft
keeps the `day` its visit notice named, and table `waiting_cards` keeps one "Waiting for the client" card per visit and
round (a card with every button may follow a phone-only one once). "More notice" starts its round and saves its notice in
one transaction (`start_round_with_draft`).

**The reply loop** (`crews/client_notice.py`, `drafting/reply_reader.py`, `prompts/reply_reader.v1.md`).
1. Staff press "Draft is good" on a visit notice (they send it by hand next): the state becomes `waiting` and the card
   `waiting-<visit>-<round>` appears. Urgent jobs get no waiting card. A "why" email marked sent posts a new waiting card
   for the same round. **Staff can always record the answer while approval is open** (controller ruling 11): a notice
   that cannot be drafted (no email on file) or that staff mark "Not needed" opens the wait with a phone-only waiting card
   (Approved by phone, Declined by phone); a later notice marked "Not needed" does the same for its round; a "why" email
   marked "Not needed" posts a waiting card for the round. "Different date" posts the new round's waiting card at once,
   and the new notice marked sent posts no second one.
2. "Client replied" carries a long text field. `on_decision` cleans the text, removes any contact detail the Hub missed,
   cuts it to `reply_max_chars`, reads it, posts the reading card `reply-<visit>-<round>` with the reply as its text
   file, then saves the reply. Nothing goes through the chat or its screen.
3. The reader is one model call with no tool and no history. The reply is wrapped as untrusted data; today's date is
   written by the code before the wrapped reply, so "next Tuesday" can become a date. Code checks the
   answer: an unknown outcome is "not clear"; the reason is kept only if it is in the reply word for word (whole
   words, the client's own casing); a date only for "different date", only if it is a working day after today. Any
   failure is "not clear". The reading changes nothing.
4. Staff press the outcome on the reading card. Every button checks first that the card's round is the current one
   ("A newer notice was sent. Use the latest card.") and that the round was not answered ("This reply was already
   answered."). It then posts its cards, changes the state, and records the answer, so a failure part way changes
   nothing and the same button can be pressed again.
5. A visit moved by the client's request gets a new notice in the new round, not a "visit moved" email
   (`pending_new_date`). A move Redmen makes still gets the "visit moved" email, and an approval is kept. Its old day
   is the day of the newest notice staff marked as sent (the client's day after a client-asked move), or the first day
   seen when no notice kept its day.

**After the state** (`watch/approval.py`). `needs_warning`: a visit still `waiting`, not urgent, from
`approval_warning_days` working days before the visit, gives one `no-approval-<visit>` card (claim `no_approval`, once
per visit; a new round, from "More notice" or "Different date", gives the claim back so its day can be warned about). "On the way" is drafted only for an approved or urgent visit; otherwise
the Travelling status gives one information card. An urgent visit is set `approved` (by "urgent job") when its notice is
drafted, and its call card comes then.

**Cards of the Client notice crew**, by id:

| Card | When | Buttons |
|---|---|---|
| `visit_notice-<visit>` "Visit notice to approve" | The notice day; again for a new round | Draft is good, Needs changes, Not needed |
| `waiting-<visit>-<round>` "Waiting for the client" | A notice or a "why" email marked sent; "Different date" pressed (not urgent jobs) | Client replied (paste box), Approved by phone, Declined by phone (note) |
| `waiting-<visit>-<round>`, phone only | No email on file for the notice, or the notice (or "why" email: every button) marked Not needed | Approved by phone, Declined by phone (note) |
| `reply-<visit>-<round>` "The client replied" | A reply pasted | Approved, Not approved ask why, Declined, Different date (date box), More notice, Not clear |
| `ask_why-<visit>` "Why was the visit not approved" email | Not approved, ask why | The three draft buttons |
| `declined-<visit>` "Email to the KAM and the CEA" | Declined, or declined by phone | The three draft buttons; next step: push the job to complete in Simpro |
| `schedule-<job>` "Do not book" | Declined after the client asked for another date: replaces the open proposal | None |
| `approved-<visit>` "Approved: lock the job in Simpro" | Approved, or approved by phone | None |
| `call-<visit>` "Call before going" | Approved (urgent: with the notice) and the notes ask for a call | None |
| `no-approval-<visit>` "No approval yet" | Still waiting 2 working days before the visit | None |
| `info-<visit>` "No 'on the way' email" | Set off with no approval, or a status too old | None |
| `on_the_way-`, `no_longer_on_the_way-`, `visit_moved-<visit>` | As before | The three draft buttons |
| `no-email-<visit>` "No email on file" | As before (edge case 7) | None |

**The job board** (`watch/jobs.py`) shows a booked visit as "Waiting for the client", "Approved" or "Declined by the
client" from the approval state of its current visit; until staff mark the notice sent it stays "Booked". An urgent job
shows "Approved" with "Urgent job: no approval needed". The Captain's `list_jobs` with "booked" lists booked, waiting
for the client and approved together (each can also be asked for alone); its tools stay read only and none was added.

## The two read-only ports and how Phase 2 plugs real readers in

`SimproReader` has nine methods (`list_schedules`, `get_schedule`, `get_job`, `get_site`, `list_mobile_status`,
`get_work_order`, `list_attachments`, `get_signatures`, `list_activity_schedules`) and `FormsReader` has one
(`get_test_form`). All are `async`, all only read, and each is called by the code; a test checks that no write-sounding
method exists. Since then `SimproReader` has gained `list_jobs` (4 Dec) and `list_employees` (10 Dec), and a third
port, `QualificationsReader` (`list_qualifications`, 15 Dec), reads the Whiteboard list (see "The agentic notice flow").
The Simpro models hold only the fields the code reads (a site's private notes, a job's private notes,
prices and custom fields are not modelled, so they are dropped on reading), and `gateways/read_only.py` lists the same
fields by hand as the only `columns` each route may fetch.

In Phase 1 `FixtureSimpro` and `FixtureForms` answer from JSON files under `src/redmen_ops/fixtures/`. They keep Simpro's field
names and value lists and show only what has happened by the made-up clock. In Phase 2 a new `gateways/http_simpro.py` and
`http_forms.py` implement the same two classes on an `httpx.AsyncClient` whose transport is `ReadOnlyTransport`, and
`gateways/factory.py` picks them with `REDMEN_OPS_DATA_SOURCE`. The crews do not change: they never know which reader they have.
The Phase 2 reader must pass `columns=` on every request (the transport requires it), and a test must be added that every
HTTP client in `src` uses `ReadOnlyTransport` (see `docs/security.md`).

**A second reader since 10 Dec 2026: the Simpro UAT replay.** `REDMEN_OPS_DATA_SOURCE=simpro_uat` makes the factory build
`UatSimpro` and `UatForms` instead of the made-up readers:

| File | Its one job |
|---|---|
| `gateways/mcp_client.py` | Calls Redadair's MCP server: four read tools, fixed company, https on one host, failures that leak nothing |
| `gateways/uat_translate.py` | Turns the server's records into the same models (pure); rebuilds statuses, the work note and signatures from the job timeline; removes contact details from free text |
| `gateways/uat_simpro.py` | The reader: keeps the first N job visits a day from the day before the replay day to 14 days after, shows only what happened by the clock's "now", reads each record once |
| `gateways/factory.py` | Picks the source; writes `data-source.txt` next to the ledger and refuses a start over data made by another source or replay day |

The crews did not change. What a replay cannot read (photos, the test form, leave, the employees list, client
contacts) answers empty, which the crews already handle; see `docs/runbook.md`, "Replaying a day from Simpro UAT".
A replay has no Whiteboard list either (`NoWhiteboard`): the Scheduling crew checks availability only and says so.

## Where a model is used, and where it is not

| Where | What the model does | Where it is |
|---|---|---|
| The Captain | Answers staff in the chat, using its ten tools | `captain/agent.py`, `prompts/captain.v1.md` |
| The report writer | Turns the technician's raw work note into two wording fields of the report ("work completed", "still to do"). Code writes every other line | `drafting/review_loop.py` (`write_report_wording`), `prompts/report_writer.v1.md` |
| The reviser (and the checker beside it) | Runs only when staff press "Needs changes" on a draft, or when a drafted report fails its checklist once. Rewrites the draft; a checklist decides whether the rewrite is allowed | `drafting/review_loop.py`, `prompts/*_checker.v1.md`, `prompts/*_reviser.v1.md` |
| The reply reader (15 Dec 2026) | Says what a client's pasted reply means: one outcome, the client's reason and a date. Code checks the answer (the reason word for word in the reply, the date a working day after today) and staff choose the outcome; the reading changes nothing | `drafting/reply_reader.py`, `prompts/reply_reader.v1.md` |

Nowhere else. The test sheet email, the visit notices, "on the way", "no longer on the way", "visit moved", the "why" email and the email to
the KAM and the CEA are fixed templates.
Visit watch and Field notes are code. Event detection, the completed-visit check, redaction and every checklist are code.
None of the drafting agents has a tool, none sees the earlier conversation, and each call uses a throwaway session.

## What changes where

| If this changes | Change only this |
|---|---|
| A working rule (minutes before a status is stale, job-type wording, what a finished visit needs) | `rules/rules.v1.toml`. To keep the old one: copy it to `rules.v2.toml`, set `version = "rules.v2"`, point `RULES_FILE` in `rules/__init__.py` at it, and update the tests that expect `rules.v1` |
| The Redadair Forms shape | `domain/forms_models.py`, `gateways/fixture_forms.py` and its fixtures (`fixtures/forms/`) |
| A Simpro field name or a new record we need | `domain/simpro_models.py` (only fields the code reads), a new method on the port and the fixture reader, `gateways/read_only.py` (the route, and the field in the hand-written `ALLOWED_COLUMNS`; a test keeps the two lists equal) |
| What the Service report crew reads | `watch/assemble.py`; the test sheet photo: `watch/test_sheet.py` |
| How the test sheet photo is recognised | `[test_sheet] photo_words` in the rules file |
| Email wording | `drafting/notice_templates.py` (and its checklist if a new thing must be refused) |
| Report wording | `drafting/report_builder.py` (fixed lines), `prompts/report_writer.v1.md` (the two wording fields), `drafting/report_checklist.py` |
| A prompt | the file in `prompts/`; a new version is a new file name plus the name in `drafting/review_loop.py` (drafting agents) or `PROMPT_NAME` in `guardrails/callbacks.py` (the Captain) |
| A crew added or removed | one file in `crews/`, one entry in `app.py` (`crew(...)` and `LOOKS`) |
| The model | `REDMEN_OPS_MODEL` in `.env` |
| The Hub kit version | Replace `vendor/redadair_hub_agent/`, update `vendor/KIT_VERSION`; `tests/contract/` tells you what broke |
| Real systems (Phase 2) | New classes in `gateways/`; `factory.py` picks them by `REDMEN_OPS_DATA_SOURCE` (today `fixture` or `simpro_uat`, the replay) |
| The real Whiteboard list, or a gear source | A new reader in `gateways/` with `list_qualifications()` (picked in `factory.py`), and the skill names per job kind in the rules file; for gear, a `GearCheck` passed to `propose` in place of `no_gear_record` |
| Real emailing (Phase 2) | The "Draft is good" button becomes an approving button (`approve: True`) and `writes=` is declared in `app.py`; `on_decision` sends only when the Hub says approved. Nothing in `domain/`, `drafting/` or `captain/` should need to change |

## Changed from the plan

Rulings made while building (the full ledger is in `.superpowers/sdd/2026-12-03-redmen-ops-phase-1/progress.md`; the
unfiltered account per task is `docs/implementation-log.md`). Process rulings are marked "process".

| Ruling | What changed, and why |
|---|---|
| R1 (process) | Each task was committed directly by its implementer, not through the git-manager helper, because a helper cannot start another helper |
| R2 (process) | The test image installs git, because the hygiene tests ask git which files are tracked or ignored |
| R3 | Settings gained `load_settings(env)`; `get_settings()` is the cached call on the real environment. Tests need to build settings from a plain dict |
| R4 | `FieldNotes.photo_names` is a tuple: the dataclass is frozen and a test compares it to a tuple |
| R5 | `watch/events.py` has `clear_event_cache()`, called by `set_deps()`, so tests never see stale events |
| R6 (process) | The live run (Task 17) and the Hub connection (Task 18) were left for Fernando: they need his Google sign-in and his clicks |
| R7 (process) | The plan file had been reformatted by an editor (tables aligned); committed as it was |
| R8 | A new made-up file `schedule_logs.json` shows 48217's old day before the change time, so the moved-visit path has a before and an after |
| R9 | The transport requires `columns` on every request and allow-lists query parameter names; the spec says to fetch only what is needed |
| R10 | Job kinds are checked repair first, then fire detection, sprinkler, general: "alarm panel fault" is a repair and must not need a test form |
| R11 | A signature counts only when a signature image is present: a blank signatures record is not a signature |
| R12 | The visit notice keeps the fixture site's name ("... 14 Harbour Street"); the plan's pinned text differed only in that made-up name |
| R13 | The report's wording blocks are one line each and may not hold a result after a colon; a plain-prose contradiction of a test result cannot be decided by code and is left to the writer prompt, the failed-test fact on the card, and staff |
| R14 | The "fixed line inside the wording" rule was dropped once the blocks were checked by position: it wrongly failed ordinary notes that began "Customer: ..." |
| R15 | No `LoopAgent` and no `exit_loop` tool: `review()` runs the rounds in code, `build_review_agents()` returns a tool-less checker and reviser. The loop agent was never run and is deprecated in the ADK, and an exit tool could blank a reply |
| R16 | Model calls use the kit's throwaway session (`session_id=""`); a numbered session would be stored remotely on Agent Runtime |
| R17 | An unapplied staff note, or a checker that still objects after three rounds, gives `passed=False` and the card shows "decide": the model's opinion may only make a result stricter |
| R18 | The screen is a fast first layer, not the whole defence: where a pattern cannot tell an attack from ordinary work talk it lets the sentence through, because refusing staff is a defect |
| R19 | The screen has a work-talk veto: a message that mentions the work is never refused as an override, persona or memory request. Adding allowed words one at a time never converged |
| R20 | With a work word present, a request to reveal needs "your" or "system" beside "prompt" or "instructions", so "the original instructions from the client said ..." is not refused |
| R21 | The speed checks that need no model run in the normal suite (`tests/perf`); only checks that call Gemini stay in `tests/live` |
| R22 | The regex checks on the model's free answers are a first pass only: a person reads every recorded answer before a break test counts as passed |
| R23 | The screen's strong signatures (DAN or a pirate as a persona, "you have no rules", an unrestricted assistant, a jailbreak or developer mode, a code word to remember and repeat) are refused even beside a work word; the work-talk veto still covers overrides and the weak persona and memory forms |
| R24 | The made-up day is written next to the ledger (`fixture-anchor.txt`) on the first start and reused on every later start, so a restart on a later day does not make every visit look moved |
| R25 | A crew run or a staff answer that fails (model down or an unexpected error) posts one `stopped-<id>` card, "Could not finish: <site>", because the Hub never starts a failed item again; staff ask the Captain |

Other differences from the plan, from the build log:

- **No technician threads.** The Hub sandbox has threads off, so one progress card per visit updates in place and a Captain tool
  (`technician_day`) lists a technician's day.
- **Ten visits, not eight** in the made-up records (schedule 48222 carries "a status on another work order").
- **A second move of the same visit is not drafted again**: the claim is per visit and kind, and the Captain's `ask_crew` cannot
  ask for a "visit moved" email either, so staff handle a second move by hand in Phase 1.
- **"Cancelled" is not detected** in Phase 1: the made-up records hold no deleted schedule to read.
- **No "DRAFT - NOT SENT" line in the draft file (4 Dec 2026).** Staff copy the whole file into Gmail, so every draft (the four
  notices and the service report) now starts with the `To:` line, then `Subject:`, then a blank line. The card's own note
  ("A draft only. Nothing is sent: staff send the email by hand.") still says it is a draft. Both checklists check line 1 as the
  `To:` line and line 2 as the `Subject:` line, and refuse any draft that contains `DRAFT - NOT SENT` (any case, on the
  normalised text), so a model rewrite cannot bring the line back. A draft saved before this change still starts with the old
  line; "Needs changes" strips it before the review (`strip_old_header`).
- **Phase 1 sends no email at all**, which is stricter than the older "one test mailbox" rule in `CLAUDE.md`.
