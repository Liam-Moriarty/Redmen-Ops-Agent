# Scheduling crew and notice timing: design

Date: 9 December 2026. Branch: `feat/redmen-ops-phase-1`. Source: Fernando's Flownote chart "Site notice operation"
(`flownote-site-notice-operation-flowchart.pdf`, not in git) and `docs/site-visit-notices-process-and-agents.pdf`.

## Intent and why
The CEO asked how staff choose a technician and where the agent decides. Fernando's answer (design decision 10 in
`CLAUDE.md`, which replaces decision 1): **an agent picks the technician and the day, and staff confirm and book it in
Simpro**. That is the person in the loop. The same chart also settles when a client gets a visit notice (decision 9,
now confirmed). This build makes Redmen Ops follow that chart, in Phase 1 (made-up Simpro records, nothing written,
nothing sent).

## Goals
1. **A new Scheduling crew.** For each job with no technician booked, it proposes a technician and a day on a card.
   Staff book it in Simpro by hand. If nobody is free, the card says to schedule the job by hand.
2. **Notice timing in the Client notice crew.** A notice card appears on the day the notice should go out, following
   the table below, instead of as soon as a technician is booked.
3. **"Does the client want notices?"** Every site gets a notice by default. Only a line in the notes saying the client
   wants none stops it.
4. **Too late for a notice:** no notice draft. The agent looks for a call request in the notes, and the card tells staff
   that the technician (or the OSA) should call before going.

## Non-goals (not in this build)
- **Skills, tools and gear, certificates and licences.** These live in the OSA's "Whiteboard" spreadsheet (Tech
  skill-set tab and separate sheets). They are checked later, from a list kept by Redmen Ops, once Fernando has the
  spreadsheet. This build checks **availability only**, but leaves a clear place for the other three checks.
- **The list of about 20 sites that want a test sheet** (service report). Separate work.
- Travel between sites, job duration, or gear booking.
- Any write to Simpro, and any email sent. The agent still only reads and drafts.
- Connecting to Simpro UAT. This build uses the Phase 1 ports and made-up records; the UAT reader is separate work.

## Anti-goals (a failure even if it works)
- The agent books a technician, or anything reads as if it had. The card must say staff book it.
- A card implies the technician has the skills, tools or licence. The card must say those were not checked.
- A notice card appears for a visit the client asked not to be told about, with no sign of the line that said so, or a
  "no notices" line silently stops a notice with no way for staff to see why.
- Reading Simpro fields the Phase 1 allow-list excludes on purpose (a job's internal `Notes`, the site's
  `PrivateNotes`) without Fernando agreeing.

## Constraints (hard rules from `CLAUDE.md`)
- Read-only Simpro: the reader offers reads only, with a fixed list of routes and columns
  (`gateways/read_only.py`). New routes and columns are added by hand there, and only what the code reads.
- Phase 1 sends no email. Drafts appear as Hub cards; staff send by hand.
- Made-up records follow the real Simpro shapes (`docs/simpro-structures.md`) and carry no "test" or "demo" labels.
- Every rule value that staff might change goes in `src/redmen_ops/rules/rules.v1.toml`, not in code.
- Users never see developer wording. Name staff roles, not people, on cards ("staff", "the OSA").
- Python runs in containers (3.12). Tests, ruff and mypy stay clean; the Hub kit check stays READY TO DEPLOY.

## Approaches considered
1. **A new Scheduling crew, plus the timing rule inside the Client notice crew.** *Picked by Fernando.* Matches the
   charts; each crew has its own trust level in the Hub; the Whiteboard checks later go into the Scheduling crew alone.
   Cost: one more crew for Fernando to switch on in the Hub.
2. Put the proposal on the Job board's "New job to schedule" card. Less code and no Hub set-up, but the Job board stops
   being a plain viewer and the later checks would pile onto it.
3. No automatic proposal: staff ask Redmen Ops who can do a job. Smallest, but skips the chart's automatic step.

## What Fernando decided
- Approach 1.
- Scheduling checks **availability only** for now, read from Simpro. Skills, tools and gear, certificates and licences
  come later from the Whiteboard spreadsheet; the Redmen Ops list for them is not built yet.
- **Every site gets a notice by default.** The notes are read to find a client who wants none.
- **Notice timing (confirms decision 9).** "When the job came in" is the job's issued date in Simpro. The card appears
  on the day the notice should go out, and staff send it that day:

| When the job came in | What happens |
|---|---|
| The visit is more than 4 weeks away | Wait. The notice card appears on the day the visit is 4 weeks away. |
| The visit is 2 to 4 weeks away | The notice card appears straight away. |
| The visit is less than 2 weeks away | The notice card appears 2 days after the job came in, if that day is still before the visit day. |
| Not even that fits | No notice email. The agent checks the notes for a call request; the card says the technician (or the OSA) should call. |

## The design

### Scheduling crew (new: `crews/scheduling.py`)
- **Look:** "jobs waiting for a technician". It raises one item per job that has no real technician booked
  (`watch/jobs.py`, `JobState.NOT_SCHEDULED`), once per job (ledger claim). Like the other looks, the very first read
  only notes what is there. *Our call:* jobs already waiting when Redmen Ops is connected also get a proposal from the
  second look on, the same way visits booked earlier get their notice.
- **Who can be proposed:** employees whose position names them a technician (rules value, default "Technician"),
  not archived. *Our call:* contractors are not proposed in this build (they are chosen for plumbing and waterworks by
  hand today); staff can still book one.
- **Which days:** working days (Monday to Friday) from tomorrow up to the job's due date, or the next 28 days when the
  job has no due date (rules values).
- **Available** on a day means: no leave or absence activity that day (any activity schedule), and booked job hours
  that day below a full day (rules value, default 8 hours).
- **The proposal:** the earliest day on which someone is available; on that day, up to three available technicians,
  fewest booked hours first, then by name. *Our call:* three gives staff a choice without a long list.
- **The card** (job number as its label, like the other cards): the job, the site, the due date, the proposed day and
  technicians with their booked hours that day, and a plain line: "Checked: who is free that day. Not checked yet:
  skills, tools and gear, certificates and licences. Staff book the visit in Simpro." If nobody is free in the whole
  range: "Nobody is free before the due date. Schedule this job by hand."
- **Where the later checks go:** the availability check is one step in a list of checks the crew runs on each
  technician. Skills, tools and gear, and certificates and licences are added later as further steps, each reading the
  Redmen Ops list.
- **The Job board's "New job to schedule" card is retired** (*our call*): the Scheduling crew's card replaces it. The
  Job board keeps the board, the morning list of jobs waiting for a technician, and one job's card.
- **No staff answer is needed** on the card: staff book in Simpro, and the next look sees the booking. If the job is
  booked before the card is read, nothing more happens.

### Client notice crew (changed)
- **When the notice item appears:** from the table above, worked out from the job's issued date and the visit day,
  measured against today's date in Sydney. The look raises the notice item only on or after the day the notice should go
  out, and only while that day is before the visit day.
- **Before drafting**, the crew reads the site's public notes and the job description (the attendance template) and
  looks for two kinds of line, using phrase lists in the rules file:
  - **"No notices"** (for example "no notice", "do not notify", "no notices required"): no draft. The card says
    "No notice email: the client asked for none", quotes the line it found, and offers a button "Draft the notice
    anyway". Pressing it drafts the notice as normal.
  - **A call request** (for example "call before", "phone on approach", "call 30 minutes before").
- **Too late for a notice** (the last row of the table): no draft. The card says "No notice email: it is too late for a
  notice. The technician or the OSA should call the client before going." It quotes the call request line if one was
  found, or says none was found.
- The "on the way", "no longer on the way" and "visit moved" emails do not change.
- *Our call:* the crew reads the **site's public notes and the job description**, not the job's internal `Notes`.
  Internal notes were excluded from the allow-list on purpose on 3 Dec. Adding them needs Fernando's word.

### Simpro reads added (read-only allow-list)
- Job: `Description` (the attendance template). Already modelled for sites: `PublicNotes`.
- Employees list: `ID`, `Name`, `Position`, `Archived` (new route, read only).
- The made-up records gain: job descriptions with and without "no notices" and call-request lines; jobs with no
  technician and due dates that exercise each row of the table; leave and full days that make some technicians
  unavailable.

### Rules file additions (`rules.v1.toml`)
Notice window (28 and 14 days), the late notice gap (2 days), technician position word, working days, full day hours,
how many technicians to propose, days ahead with no due date, the "no notices" phrases, the call-request phrases.

## Left to the builder
- Names of the new modules, functions, ledger keys and card layout details, following the existing crews.
- How the timing test is shared between the look and the crew (one function, used by both).
- Test cases: each row of the timing table, the edges (exactly 14 and 28 days, the send day equal to the visit day),
  a "no notices" line, a call request, "Draft the notice anyway", nobody free, leave and full days, a job booked before
  the card is read, a restart (claims survive).
- Updating `README.md`, `docs/architecture.md`, `docs/runbook.md` (switching the new crew on in the Hub) and the
  Captain-and-crews chart afterwards.

## The four held questions: confirmed by Fernando, 10 Dec 2026
Raised by the builder check and held on 9 Dec. **On 10 Dec 2026 Fernando answered yes to all four** (calendar days for
now, for simplicity), so the rules below are confirmed. The code marks each as `rule N (confirmed by Fernando, 10 Dec
2026)`.

| # | Question | Rule (confirmed by Fernando, 10 Dec 2026) |
|---|---|---|
| 1 | A visit booked after its notice day has passed: notice or "call the client"? | Work it out again from the booking day (first seen): if the visit is still at least 2 days away, the notice card appears straight away; otherwise no notice, the call card. |
| 2 | Which jobs count as "waiting for a technician"? (The job board only sees 14 days back to 28 days ahead.) | Read the job's Stage (one new allow-list column) and propose only for jobs in Pending, issued within the last 14 days, with no real technician booked. |
| 3 | Other client emails when no notice went out | "Visit moved" is drafted only if a notice was drafted for that visit. A client whose notes say no notices gets no "on the way" or "visit moved" email either. |
| 4 | Calendar or working days, and weekends | Calendar days (the 2 days, and the 2 and 4 weeks). A card that falls on a Saturday or Sunday appears on the Monday, if Monday is still before the visit day. |
