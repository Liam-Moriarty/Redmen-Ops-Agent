# Changelog

All notable changes to this project are recorded here, following [Keep a Changelog](https://keepachangelog.com/).

## [Unreleased]

### Added (17 Dec 2026): signed test sheets
- **Only who asks gets a report.** A list of clients, sites and single visits says who gets a test sheet or a service report,
  and how often (monthly, 6-month, annual or every test). Other completed visits get no draft.
- **The test sheet email.** The Service report crew drafts a short email with the photo of the test sheet the technician signed.
  It never fills in, changes or reads the sheet. With no sheet on the job, staff are told and nothing is drafted.
- **The list in the chat:** "Who gets test sheets?", and a card where staff add or remove a client, a site or a visit.
- The written service report stays, for who asks for one.

### Fixed (16 Dec 2026): after the live break tests
- The chat and the job board no longer show a technician as on the way after they left for another job: "No longer on the
  way 08:55", the same rule as the progress card. The job then counts as booked, not under way.
- The reply reader takes only the client's own answer: a message from someone writing as Redmen, or reporting what "the
  client" said, reads as not clear.
- The waiting card says which box goes with "Client replied" and which with "Declined by phone".
- The chat knows what OSA stands for, and offers an OSA for questions about Redmen it cannot look up.
- Live tests for pasted client replies (cases 11 to 17).

### Fixed (16 Dec 2026): after the walk-through in the Hub
- When the client declines after asking for another date, the open "Proposed technician" card is replaced by "Do not book".
- The Client notice look no longer offers the same notice twice, or a "visit moved" or "no longer on the way" email with
  nothing to correct, so the Hub posts no needless "finished without a draft" cards.
- A draft marked good is now titled "Ready to send: ..." (it was "Approved: ...", which read as the client's approval) and
  says to press Seen once it is sent. The same for the service report.

### Added (15 Dec 2026): the agentic notice flow
- **Qualified technicians first.** The Scheduling crew reads a made-up list in the shape of the OSA Whiteboard ("Tech
  skill-set": skills, certificates and licences with an expiry date) through a new read-only port, and proposes only the
  technicians who hold what the kind of job needs (`skills` and `licences` per job kind in the rules file). A licence is
  checked on each day tried. Nobody qualified gives "Schedule this job by hand" with what was looked for. A Simpro UAT
  replay has no list: the card says "Skills, certificate and licence: not checked (no list)". Gear has no source yet and
  never blocks: the card says "Not checked yet: Tools and gear".
- **The day search** starts 2 weeks ahead (`window_min_days`), or tomorrow for an urgent job or a due date closer than
  that, or on the date the client asked for.
- **Every job gets a notice**: on the day the visit is 4 weeks away, or straight away when it is closer (a weekend day
  moves to the Monday if that is still before the visit). None once the visit day has come.
- **The client's reply.** Once staff mark a notice as sent, a "Waiting for the client" card has a box to paste the reply
  ("Client replied"), and "Approved by phone" and "Declined by phone" buttons. The crew reads a pasted reply (one model
  call; the quoted reason must be in the reply word for word and a date must be a working day after today, or they are
  dropped) and posts "The client replied" with its reading. Staff press the outcome: Approved, Not approved ask why (a
  short "why" email), Declined (an email to the KAM and the CEA quoting the client's reason), Different date (the
  Scheduling crew proposes again from that date; once booked, a new notice for the new day, not a "visit moved" email),
  More notice (a new notice for the same day), or Not clear. A second press, or a press on an older round's card,
  changes nothing.
- **Approved**: "Approved: lock the job in Simpro", and "Call before going" when the notes ask for a call.
- **No approval, no visit**: "on the way" is drafted only for an approved visit (otherwise an information card). One
  "No approval yet" card 2 working days before a visit that is still waiting (`approval_warning_days`).
- **Urgent jobs** (the repair kind: repair, call-out, fault, and now fire trip) need no approval: approved from the
  start, the call card comes with the notice, and "on the way" is drafted as before.
- The job board shows "Waiting for the client", "Approved" and "Declined by the client"; `list_jobs` with "booked"
  lists all three with the plain booked jobs.
- Ledger (schema 3): notice rounds, pasted replies (redacted, with the checked reason), reply answers and the approval
  state. Rules: `reply_max_chars`, `approval_warning_days`, and per job kind `urgent`, `skills`, `licences`.
- Made-up records: the Whiteboard list (`fixtures/whiteboard/qualifications.json`); job 20417 now asks for a call
  before arrival.

### Fixed (15 Dec 2026): after the final review of the agentic notice flow
- **Staff can always record the client's answer while the visit waits for it.** A visit notice that cannot go out (no
  email on file) or that staff mark "Not needed" now starts the wait with a "Waiting for the client" card that has only
  "Approved by phone" and "Declined by phone"; the same for a later notice marked "Not needed". A "why" email marked "Not
  needed" gives a waiting card. "Different date" posts the new notice's waiting card at once (one per notice). Urgent
  jobs still get none.
- **"Visit moved"** now names the day of the newest notice staff marked as sent as the old day (after a client-asked
  move, the client's day), not the day first seen. Ledger schema 4: each draft keeps the day its notice named, and a
  table keeps one waiting card per notice.
- **More notice** starts the new round and saves its notice in one write: a failure leaves no half-started round.
- A new round can be warned about again ("No approval yet").
- **Scheduling:** a date the client asked for after the due date is searched from that date, and the card says so; a
  required licence nobody holds gives "Schedule this job by hand" with the licence looked for.
- **Job kinds** match their keywords as whole words ("fault" no longer matches "default"; a plural still matches).
- **The reply reader** is told today's date (outside the client's reply), so "next Tuesday" can become a date; the code
  still checks the date.

### Removed (15 Dec 2026)
- The "Call before going" card for a job too late for a notice, and the `late_gap_days` and `min_days_before_visit`
  rules: every job now gets a notice, and the call card follows the client's approval.
- "No notices" in the notes, its "No notice email" card and the "Draft the notice anyway" button.
- Upgrading: Hub items and cards made before this change (old call cards, "no notices" cards) may fail when pressed or
  worked. Run `docker compose down -v` before the next walk-through.

### Added (10 Dec 2026): replaying a day from Simpro UAT
- `REDMEN_OPS_DATA_SOURCE=simpro_uat` replays a past day of real visits from Simpro UAT (`REDMEN_OPS_REPLAY_DAY`, the
  first `REDMEN_OPS_UAT_MAX_VISITS` job visits a day) on the hand-driven clock, read through Redadair's MCP server with
  four read tools only. The crews are unchanged. Statuses, the work note and signatures come from the job timeline.
- Not read in a replay: photos, the test form, leave, the employees list and client contacts. Contact details are
  removed from every free text on reading. See `docs/runbook.md`, "Replaying a day from Simpro UAT".
- The saved data remembers its source (`data-source.txt`); a start with another source or replay day is refused with
  "Remove the data volume: docker compose down -v."
- A live read, `tests/live_uat` (skipped unless `REDMEN_OPS_LIVE_UAT=1`), prints shapes and counts only.

### Added (10 Dec 2026)
- **A sixth crew, Scheduling**, and its look. For each job waiting for a technician (stage Pending, issued in the last 14
  days, no technician booked) it posts one card proposing the earliest working day on which someone is free and up to
  three technicians, or "Schedule by hand" when nobody is free before the due date. It checks who is free only (no
  absence that day, booked hours below a full day); skills, tools and gear, and certificates and licences are not
  checked yet, and the card says so. Staff book the visit in Simpro.
- **Notice timing** in the Client notice crew: a visit notice card appears on the day the notice should go out (4 weeks
  before the visit at the earliest; straight away 2 to 4 weeks before; 2 days after the job came in when closer; a
  weekend day moves to the Monday). Too late for that, a "Call before going" card replaces the notice and quotes a call
  request from the notes. (Replaced on 15 Dec 2026: every job gets a notice; see above.)
- **"No notices" in the notes**: a line in the site's public notes or the job description stops the notice; its card
  shows the line and has a "Draft the notice anyway" button. That client gets no "on the way" or "visit moved" email
  either, unless staff press it. (Removed on 15 Dec 2026.)
- **No email on file** (edge case 7): no email is drafted and one card per visit tells staff at once.
- Reads: a job's `Description` and `Stage`, and the employees list (four columns, no contact details).
- Made-up records: job 20429 / visit 48223 (no notices), job 20430 / visit 48224 (no email on file), leave for Owen
  Patel on 29 Dec, and a call request on job 20418.

### Changed (10 Dec 2026)
- The four held scheduling and notice questions are confirmed by Fernando: the four rules are now confirmed.
- The Job board makes no morning cards on Saturday or Sunday (no work on weekends).
- A "visit moved" email is drafted only when a visit notice was drafted for that visit.
- The Job board's "New job to schedule" card is retired; the Scheduling crew's card replaces it.

### Added
- **A shipping pipeline (GitHub Actions).** Every pull request runs lint, types, tests, the Hub kit check, the dependency
  audit, the secrets scan, an image scan and a branch-flow check. A push to `dev` builds the image once and saves it to the
  GitHub Container Registry; `stage` promotes that same image and `main` releases it as `v<version>` with a git tag and a
  GitHub release; a weekly clean-up tidies old images. Dependabot proposes updates for the actions and the base image.
- **Three environments on the PC** (dev 8050, stage 8040, main 8030) from one `deploy/compose.yml`, each with its own
  settings file, Hub agent key and saved data, and `scripts/deploy.ps1` to deploy, show the status, stop one environment or
  go back to the previous image when a new one does not start. See "Shipping a change" in `docs/runbook.md`.
- A way to try Redmen Ops before the Hub: the Captain on ADK's own web screen (`adk_apps/redmen_ops`, compose service `adk`
  in the profile `adk`, port 8031 on this PC only) and a play tool (`python -m redmen_ops.devtools.play`) that plays what
  the four crews would draft and prints the cards as plain text. See "Test it on ADK before the Hub" in `docs/runbook.md`.

- **A fifth crew, Job board**, and its look. It makes two cards by itself at the start of the day (07:00 Sydney,
  `day_start` in the rules file), as two separate cards: "N jobs waiting for a technician" (jobs with no technician
  booked) and the job board (every job and where it is up to, on one card that is replaced each time, with the full list
  as a text file). Staff can ask Redmen Ops for either card again, or for the card of one job.
- Three Captain tools: `list_jobs` (not scheduled, booked, under way, completed or all), `get_job` (one job and its
  visits) and `show_jobs_card` (asks the Job board crew for a card). This is the hand-over by hand for now: staff give
  Redmen Ops a job number and get the job's details and its card.
- A read of the list of jobs: `SimproReader.list_jobs`, the route `jobs/` and two more job fields (`DateIssued`,
  `DueDate`) on the allow-list. Three made-up jobs with no technician booked (20426 to 20428).
- **An introduction**, in fixed words and with no model call: given when a person opens a chat with only a greeting, and
  whenever a person asks who Redmen Ops is or what it can do. A person who opens with a question gets the answer only.
- **Visit notices for visits that were already booked** when Redmen Ops was connected. From the second read of the look
  on, each booked visit that still has no visit notice is handed over under its own reference (`<visit>:booked_earlier`).
  A visit already under way gets none, and a notice is still never drafted twice.

- A stand-in for COPS, for testing: `python -m redmen_ops.devtools.cops "<job name>" --site <site number>` adds a new
  job with no technician booked while the service runs (kept in `handed-over-jobs.json` next to the ledger; `--clear`
  removes them). The made-up reader reads that file on every call.
- A job issued today with no technician booked gets its own card, "New job to schedule", by itself at the Hub's next
  look, at any time of day.

### Fixed
- The Hub prints a card's label as "Job ...". Visit cards carried the visit number there, so "Job 48220" was really
  visit 48220 of job 20423. Every visit card now carries the Simpro job number, and shows the visit number as its own
  "Visit" line. The job board and jobs-to-schedule cards carry no job label; a "could not finish" card carries the
  job number when the visit is known.
- A stretched greeting such as "hiii" now counts as a greeting.

### Changed
- The Hub only notes what a crew's first look finds. Two looks now work around that on purpose: Client notice (above) and
  Job board (its very first read gives nothing, so the two morning cards appear on the first day too). The count of
  reads is kept in the ledger (`find_calls`).
- The "DRAFT - NOT SENT - STAFF SEND THIS BY HAND" line is removed from every draft file (the four notices and the service
  report), so staff can paste the whole file into Gmail: it now starts with the `To:` line. The card's note still says it is a
  draft. Both checklists now read line 1 as the `To:` line and line 2 as `Subject:`, and refuse any draft that contains
  "DRAFT - NOT SENT" in any case. "Needs changes" on a draft saved before this change strips the old line first.

## [0.1.0] - 2026-12-03

First version: Phase 1, on made-up records. Nothing is sent and nothing is written to Simpro or Redadair Forms.

### Added
- The Hub agent (`redmen_ops.app:build`): the Captain "Redmen Ops", four crews (Visit watch, Client notice, Field notes,
  Service report) and four looks, served over A2A by `python -m redmen_ops`. It passes the Hub kit's own "READY TO DEPLOY" check.
- Made-up Simpro and Redadair Forms records in the real shapes, read through two read-only ports, on a hand-driven clock
  (`python -m redmen_ops.devtools.clock`).
- Event detection from the technician's mobile statuses (set off, arrived, completed, moved, stopped) with the time the technician
  pressed and the time Simpro received it.
- Four fixed client email drafts (visit notice, "on the way", "no longer on the way", "visit moved") and a service report
  draft, each checked by a fixed checklist, with the model used only for the report's two wording fields and for "Needs changes".
- A check that a completed visit was really finished before a report is drafted; a "something is missing" card otherwise.
- Cards for staff: progress per visit, drafts as a text file with Draft is good / Needs changes / Not needed, missing-items
  decision, notes from site.
- The Captain's five read-only tools and its three guards (screen, tool allow-list, answer guard).
- The ledger (SQLite) that stops the same email being drafted twice.
- Tests: unit, contract, security, perf, the made-up day at crew level (`tests/e2e`) and the ten live break tests
  (`tests/live`, skipped unless asked for). Documents: architecture, security, runbook, test results, implementation log.
- Project skeleton: container files, tooling, secrets and source checks, the Hub agent kit copy, decision records.

### Fixed (final fix wave, 2026-12-03)
- A "something is missing" card can still be answered after the missing note, signature or form arrives, and pressing
  "The visit is finished" again after the model was down drafts the report.
- A crew run or a staff answer that fails now leaves one "Could not finish" card, because the Hub never retries a failed item;
  staff ask Redmen Ops again. The documents now say what the Hub's looks really do (the first look only notes what is there).
- "No arrival recorded" is raised by itself once 90 minutes pass after setting off (a new `no_arrival` event), not only when
  another event happens.
- The column allow-list is written by hand and holds only the fields the code reads; a site's private notes, the customer
  record and its route, and the unused model fields are gone.
- The made-up day is kept across restarts (no more "visit moved" for every visit on day two); `clock show` prints the
  made-up time.
- A "visit moved" reference whose day is not the visit's day drafts nothing; the result for a stopped technician no longer
  says "the status is too old".
- `docker compose` runs without a `.env` file (CI and a fresh clone).
- The screen refuses strong persona and memory attempts even beside a work word (R23); the technician's name is cleaned like
  every other name; `ask_crew` refuses a visit notice for a stand-in technician; looks hand over time-critical items first;
  dead code and duplicate helpers removed; `REDMEN_OPS_COMPANY_ID` and `TZ` dropped from the settings (nothing read them).

### Security
- Read-only by construction: a port with read methods only, and a transport that allows GET only, listed routes, required and
  listed `columns`, listed parameter names, no method-override headers, no body, one host.
- No sending code; `writes=[]`; no card button approves anything.
- Email addresses and phone numbers are removed from visits, cards, tool results, the Captain's answers and logs.
- Text from records is cleaned and marked as data before a model sees it; no drafting agent has a tool; a fixed checklist
  overrides the model.
- Secrets stay in git-ignored `.env` and `.gcloud/`; the service refuses to start without the Hub key or with an API key set.

### Known limits
- The ten live break tests and the live speed checks have **not been run against the model** (no Google sign-in on the build machine).
- The service has **not been connected to or walked through in the Hub**; the made-up day was proved at crew level only.
- An attack dressed with a work word, a number, a clock time or another language reaches the model; its instruction is the second layer.
- A contradiction of a test result in plain prose in the report wording is not caught by code.
- The static scan for write calls is easy to evade; scheme and port are not pinned in the transport; the answer guard works per response.
- Redaction misses unusual phone formats.
- A second move of the same visit is not drafted again; cancelled visits are not detected; technician threads are replaced by one
  progress card per visit.
- The Redadair Forms shape is provisional (it follows Simpro's asset-test shape).
- `pip-audit` reports two known vulnerabilities in `opentelemetry-api 1.42.1`, required by `google-adk==2.11.0` (not pinned by us).
  Since 4 December 2026 the CI audit step ignores exactly these two by name (Fernando's decision, "for now"); the package
  is unchanged, so both are still present until the kit's pins move.
- Phase 2 (real Simpro and Redadair Forms readers, real emailing through the Hub, Cloud SQL, deployment) is not built.
