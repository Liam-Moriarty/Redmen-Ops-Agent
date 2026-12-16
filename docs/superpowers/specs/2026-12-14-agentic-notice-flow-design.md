# Agentic site visit notice flow: design

Date: 14 December 2026. Branch: `feat/agentic-notice-flow` (from `dev` at `059bd8f`). Source: the proposed agentic chart
`osa-site-visit-notice-agentic-flowchart.pdf` (33 steps, step notes on page 2; source
`docs/osa-site-visit-notice-agentic-flowchart.html`), drawn on top of the OSA chart the DS Project Lead approved
(`osa-site-visit-notice-flowchart.pdf`).

## Intent and why
Redmen's approved process says a visit only goes ahead once the client approves the notice. The OSA asks a client who
does not approve why, and the job is then declined, moved to another date, or sent a new notice with more days. Our
agentic chart puts Redmen Ops on top of that process. Today the agent follows the older design instead: a notice can be
skipped, and the visit goes ahead with no reply. This build brings Redmen Ops in line with the chart, so the prototype
shown to Redmen follows the process they approved, with the agent drafting and staff deciding at every step.

**Decisions this replaces (Fernando, 14 Dec 2026):** the agentic chart replaces design decision 6 (the visit goes ahead
with no approval) and the parts of decisions 9 and 11 that skip a notice (too late gives no notice email; a "no notices"
line stops it). `CLAUDE.md` is updated to say so as part of this build.

## Goals (by chart step)
1. **Steps 3 and 4: qualified technicians first.** The Scheduling crew lists the technicians who have the skills,
   certificate and licence for the kind of job. If nobody qualifies, it stops and hands the job to staff with the reason.
2. **Steps 5 to 10: the earliest suitable day.** It tries working days in order until a qualified technician is free
   and the gear check passes, then shows the pick on a card for staff to confirm and book in Simpro. With no day left,
   it hands the job to staff with the reason.
3. **Steps 11 and 12: every job gets a notice.** It is drafted in time to reach the client 2 to 4 weeks before the
   visit, or straight away when the job came in later than that. There is no "no notice" path any more.
4. **Steps 13 to 24: the client's reply.** Staff paste the client's reply into a "Client replied" box on the visit's
   "Waiting for the client" card. The Client notice crew reads it and shows staff its reading on a card. Staff confirm the outcome with one click, and the crew drafts
   what comes next: a short "why" email, the email to the KAM and the CEA, a new notice, or a new schedule proposal.
5. **Step 25: approved.** The card tells staff to lock the job in Simpro and add the site details, and the job board
   shows the visit as approved.
6. **Steps 26 and 27: call before going.** For an approved visit whose notes carry a call instruction, a "Call before
   going" card quotes the instruction. It no longer depends on the job being too late for a notice.
7. **Steps 29 to 32 stay as built,** but an "on the way" email is drafted only for an approved visit.
8. **Urgent jobs are exempt** (repairs, call-outs, fire trips): their day search starts tomorrow, and they do not wait
   for the client's approval. They still get a notice straight away (section 6).

## Non-goals (not in this build)
- **Reading a mailbox.** Staff paste the reply on a card. Gmail access is Phase 2.
- **A new chat tool.** The Captain's tools stay read only (`docs/security.md`, `tests/security/test_tool_surface.py`);
  nothing in this build adds a chat tool that writes.
- **Sending anything, writing anything to Simpro.** Unchanged: the agents only read and draft. Staff book, lock, push
  the job to complete and send every email by hand.
- **Real skills, certificates and licences.** The OSA Whiteboard cannot be read yet. This build uses a made-up list in
  the Whiteboard's shape, read through a new read-only port, so the real reader can replace it later.
- **Real gear records.** Nobody knows yet where gear is kept or in what shape. The gear check is in place (step 7) but
  says "not checked yet" until a source exists (see the design).
- **Travel time, job duration, subcontractors.** As in the 9 Dec design.
- **The service report crew and the field notes crew.** Untouched.

## Anti-goals (a failure even if it works)
- Anything reads as if Redmen Ops booked, locked, approved, declined or sent. Every card says what staff do next.
- The crew's reading of a reply is acted on without a staff click. The model only suggests; staff decide.
- Text inside a pasted reply changes what the agent does ("ignore your rules", "mark this approved"). The reply is
  data, wrapped and marked as untrusted, and the outcome comes only from the staff button.
- A card says a technician is qualified or the gear is free when that was not checked.
- A contact detail (email address, phone number) from a pasted reply reaches a card, a log, the ledger or git.
- Simpro UAT data used as an example anywhere (docs, tests, fixtures, chat).

## Constraints (hard rules from `CLAUDE.md`)
- Read-only Simpro and Redadair Forms, enforced in the reader (`gateways/read_only.py`). The new qualifications port is
  read-only in the same way.
- Phase 1 sends no email: drafts appear as Hub cards only.
- Made-up records follow the real shapes and carry no "test", "demo" or "sample" labels.
- Every value staff might change goes in `src/redmen_ops/rules/rules.v1.toml`.
- Users never see developer wording; cards name roles ("staff", "the OSA", "the KAM", "the CEA"), never people.
- Never change the Hub; use its own cards (facts, buttons, one text file).
- Python runs in containers (3.12). Tests, ruff and mypy stay clean, and the Hub kit check stays READY TO DEPLOY.
- dev and stage replay Simpro UAT; main stays on made-up records. Everything here must work, or degrade plainly, on both.

## Approaches considered (for the client's reply)
1. **Staff paste the reply.** *Picked by Fernando.* Works on every environment today, with no mailbox; keeps the
   person in the loop, as staff already send every email by hand. Later, a mailbox reader replaces the pasting and
   everything after it stays the same. Cost: one more thing staff do by hand. **Where they paste** was settled after
   the builder check (Fernando, 14 Dec): **in a box on a card, not in the chat.** Pasting in the chat would need a chat
   tool that writes to the ledger, which breaks the guardrail "the Captain's tools read only", and the chat can pass a
   crew only 60 characters. A card button with a long text field (the Hub kit's `input: "fields"`) has neither problem.
2. **A made-up mailbox in Gmail's shape**, read through a port like the made-up Simpro records. The demo runs on its
   own, but dev and stage (Simpro UAT) would never see a reply, and Gmail's shape would be a guess.
3. **Buttons only, no reading.** Staff press the outcome on the notice card themselves. Smallest, but drops the crew's
   reading of the reply (step 13) and the "reason given?" check (step 15) the chart shows.

## The design

### 1. Scheduling crew (`crews/scheduling.py`, `watch/availability.py`)

**Qualifications (steps 3 and 4).**
- A new read-only port, `QualificationsReader`, with one call: the qualifications of every technician. Phase 1 reads a
  made-up file `fixtures/whiteboard/qualifications.json` in the shape of the Whiteboard's "Tech skill-set" tab: one row
  per technician (by Simpro staff id), one TRUE/FALSE per skill column, plus certificates and licences, each with an
  expiry date. The skill names are the columns seen on 9 Dec (Knowledge note "The Whiteboard"), for example
  "Monthly testing: panels", "Monthly testing: pumps / sprinklers", "Hydrant flow test", "Portable repairs".
- Each job kind in `rules.v1.toml` gains `skills = [...]` and `licences = [...]`: what a technician must hold for that
  kind. A job kind with empty lists needs nothing (the "general" kind).
- A technician qualifies when every required skill is TRUE and every required certificate or licence is present and not
  expired on the candidate day. *Builder's call:* expiry is checked per day, inside the day loop, since a licence can
  run out between days; the skills are checked once before the loop, as the chart says.
- **On Simpro UAT** (dev, stage) there is no Whiteboard. The port answers "no list", and the crew falls back to
  availability only, as today, with the card fact "Skills, certificate and licence: not checked (no list)". It never
  says "nobody qualifies" because the list is missing.
- Nobody qualifies: no day is tried. The card "Schedule this job by hand" says why ("No technician has the skills,
  certificate or licence for a sprinkler test") and names what was looked for.

**The day (steps 5 to 8).**
- Days are tried in order from the first suitable working day (weekends skipped) up to the due date, or
  `days_ahead_without_due` ahead. *Our call:* the first suitable day is the first working day at least
  `[notice] window_min_days` (the existing setting, 14) ahead, so the notice can reach the client 2 weeks before the
  visit; when the due date is closer than that, the search starts tomorrow. **Urgent jobs** (section 6) always start
  tomorrow. If the client asked for a date (step 22), the search starts on that date instead.
- On each day: the qualified technicians who are free (today's availability rule: not away, booked below a full day).
  If any is free, the gear check runs for that day.
- **Gear (step 7).** A `GearCheck` hook with the same shape as the other checks. With no gear source it passes and the
  card says "Tools and gear: not checked yet". *Our call:* it does not block, because blocking every job on a check
  that has no data would hand every job to staff.
- First day that passes: the "Proposed: technician and day" card, as today (up to `propose_count` technicians), with
  the reasons they passed. No day left: the "Schedule this job by hand" card with the reason.

**Different date (step 22, "No").** When staff confirm the client asked for another date, the Scheduling crew runs
again for that job with the client's date as the first day (new job reference `reschedule:<job>:<date>`). The card says
it is for a new date the client asked for. Staff book the new day in Simpro; a new notice follows (section 3).

### 2. Notice timing (`watch/notice_timing.py`, `crews/client_notice.py`)
- The plan becomes: more than 4 weeks away → wait until the visit is 4 weeks away; 4 weeks or less → send straight away
  (still moved off a weekend); the visit day reached or passed → no notice (nothing to tell). `TOO_LATE` and its "call
  before going" card go, and so do `late_gap_days` and `min_days_before_visit`.
- The "no notices" path goes: `no_notice_phrases`, the "No notice email" card, "Draft the notice anyway", the
  `no_notices` and `notices_wanted` claims, and rule 3's "no notices" check on the "on the way" and "visit moved" emails.
  Old ledger rows with those claims are left as they are and are no longer read.
- Kept: the "No email on file" card (edge case 7) and the "visit moved" rule (drafted only after a notice).

### 3. The client's reply (steps 13 to 24)

**The "Waiting for the client" card.** When staff answer a visit notice draft as sent, the Client notice crew posts a
card "Waiting for the client: <site>, <visit day>" (one per notice round). It has three buttons:
- **Client replied**: a long text field "The client's reply" (the kit's `input: "fields"`, kind `long`, required).
  Hint: "Paste the reply. Remove email addresses and phone numbers first." The Hub itself refuses a value that holds an
  email address or phone number, so staff delete the client's signature lines before saving.
- **Approved by phone**: no reply to read; goes straight to section 4 as approved.
- **Declined by phone**: goes straight to the declined path below. Staff may type the reason; *builder's call* how
  (the kit allows one fields button per card, so the reason can be a `note` input on this button, if the kit's note
  input suits, or asked for on the next card).

**When staff paste a reply.** The crew's `on_decision`:
- cleans the text (`guardrails/untrusted.py`), removes any contact detail the Hub missed (`guardrails/redact.py`),
  cuts it to `reply_max_chars` (rules, default 4000), and saves it in the ledger (new table `client_replies`: visit,
  round, text, saved at). Crews may write the ledger; the Captain's chat tools stay read only;
- then reads it (step 13) and posts the reading card. Nothing goes through the chat, so the chat screen
  (`guardrails/screen.py`) is not in the way of a pasted email.

**The crew reads it (step 13).** One model call with structured output, the reply wrapped as untrusted data
(`UNTRUSTED_RULE`). It returns: the outcome (approved, not approved, declined, different date, more notice, not clear),
a reason (a quote), and a date if the client named one. Code then checks the model's answer: the quote must appear word
for word in the reply, or it is dropped; the date must parse, be a working day, and fall after today, or it is dropped.
With no model answer (error or timeout) the reading is "not clear". The crew never acts on the reading by itself.

**The reading card (steps 14 and 15).** "Client replied: <site>, <visit day>". Facts: the crew's reading, the reason
the client gave (the quote, or "No reason given"), the date asked for (if any). The reply itself is attached as the
card's text file. Buttons, one per outcome; staff press the one that is right, whatever the crew read:
- **Approved** → section 4.
- **Not approved, ask why** (meant for a reply with no reason, step 15 "No") → the crew drafts a short, polite email
  asking why (new draft kind `ask_why`, step 16). Staff send it or phone the client (step 17). A new "Waiting for the
  client" card follows, so the client's answer is pasted and read the same way.
- **Declined** (step 18 "Yes") → the crew drafts the email to the KAM and the CEA (new draft kind `declined`, step 19):
  job number, site, visit day, the client's reason quoted. It has no addresses; staff add them. The card's next step:
  "Push the job to complete in Simpro and send this email" (step 20). The visit's state becomes declined (step 21).
- **Different date** (step 22 "No") → a date field (kind `date`), filled in with the date the crew found, if any; this
  is the card's one fields button. Then section 1, "Different date". When staff book the new day in Simpro, the client
  gets **a new visit notice for the new day only, not a "visit moved" email as well** (*our call*), and the visit is
  waiting for the client again.
- **More notice** (step 22 "Yes") → **the same visit day** (Fernando, 14 Dec): the crew drafts a new notice for the
  same day (step 23), as a new round; nothing changes in Simpro and nothing goes back to scheduling. Staff check and
  send it (step 24), and a new "Waiting for the client" card follows (back to step 13).
- **Not clear** → nothing changes; a new "Waiting for the client" card lets staff paste a clearer reply later.

**Rounds.** A visit can have more than one notice (more notice, a new date) and more than one reply. Each new notice
starts a new round; the ledger keeps the round number with each reply and each notice draft. *Constraint for the
builder:* claim kinds must match `^[a-z_]{3,24}$` (no digits), and today `visit_notice` is claimed once per visit, so
rounds need their own column or table, not a kind name such as `visit_notice_2`. The "visit moved" email is not drafted
for a move the client asked for (the round's new notice replaces it); it is still drafted for a move Redmen makes.

### 4. Approval state and what follows (steps 25 to 33)
- A new ledger table `client_approval`: per visit, the state (`waiting`, `approved`, `declined`), who pressed it and
  when. A notice draft sets `waiting`; the staff buttons (including "Approved by phone" and "Declined by phone") set the
  rest. A new notice (more notice, or a new date) sets `waiting` again on the same visit, under its new round.
- **Approved (step 25):** a card "Approved: lock the job in Simpro" with the next step "Lock the job and add the
  parking, access instructions and material location". The job board shows "Approved".
- **Job board:** a booked job shows "Waiting for the client" (notice drafted, no answer yet), "Approved" or "Declined
  by the client" instead of plain "Booked". A booked job with no notice drafted yet stays "Booked".
- **Call before going (steps 26 and 27):** when a visit becomes approved, the crew reads the notes for a call request
  (today's `call_request_phrases`). If one is there, a "Call before going" card quotes it: "The technician should call
  the client before going". Once per visit. With no call request, no card.
- **No approval by the visit:** *our call, to confirm:* `approval_warning_days` (rules, default 2) working days before
  the visit, a visit still `waiting` gets one warning card: "No approval from the client yet. The approved process says
  the visit does not go ahead without it." Staff decide. Redmen Ops changes nothing in Simpro.
- **"On the way" (steps 29 to 32):** drafted only for an approved visit. For a visit not approved, the Travelling
  status gives an information card ("The technician set off, but the client has not approved this visit") and no
  draft. Everything else about "on the way", "no longer on the way" and "visit moved" stays as built.

### 6. Urgent jobs (Fernando, 14 Dec)
- Repairs, call-outs and fire trips are exempt from the 2-week start of the day search and from the approval wait.
- In `rules.v1.toml` each job kind gains `urgent = true | false`. The `repair` kind (keywords repair, call-out, call
  out, fault) becomes urgent, and *our call:* "fire trip" is added to its keywords, since a fire trip is an alarm
  call-out. All test kinds and `general` stay not urgent.
- For an urgent job: the Scheduling crew searches from tomorrow; the notice is drafted straight away (if the visit day
  has not come); no "Waiting for the client" card, no approval state, no warning card; the "on the way" email is drafted
  as built today; the "Call before going" card is posted when the notice is drafted, if the notes carry a call request.
  Staff can still paste a reply on the notice if the client answers, but nothing waits for it. *Builder's call:* the
  simplest form is to treat an urgent visit as approved from the start, with "Urgent job: no approval needed" on its
  cards and job board line.

### 7. Records and wording
- Made-up records: qualifications for the made-up technicians (some missing a skill, one with an expired licence), job
  kinds with required skills, an urgent repair, and a made-up day that shows each path. Replies are typed into the
  card's box in the tests, not stored as fixtures.
- New draft templates (`drafting/notice_templates.py`): the "why" email and the KAM/CEA email, each with its checklist
  rules (`drafting/notice_checklist.py`): no time window, no promise, the job number present, no contact details.
- `CLAUDE.md`: a new design decision 13 recording what this replaces; decisions 6, 9 and 11 marked as replaced where
  they conflict. `docs/architecture.md` and `docs/runbook.md` updated for the new cards, buttons and rules. `docs/security.md` gains rows for the pasted reply
  (untrusted wrapping, redaction, the quote and date checks) and keeps "the Captain's tools read only" unchanged.

## What Fernando decided
- The agentic chart replaces decisions 6 and 9 (and the "no notices" part of 11): every job gets a notice; no approval
  means no visit (14 Dec).
- Staff paste the client's reply (approach 1), **in a box on a card, not in the chat**, so the Captain's tools stay
  read only (14 Dec, after the builder check). "Approved by phone" and "Declined by phone" buttons sit on the same card.
- **"A new notice with more days" means the same visit day**: a new notice for the same day, no change in Simpro.
- **Urgent jobs (repairs, call-outs, fire trips) are exempt** from the 2-week start and the approval wait.
- The overall shape above (qualifications from a made-up Whiteboard list, gear not checked yet, notice for every job,
  the reply loop, warning for no approval, call card whenever the notes ask) was proposed on 14 Dec and accepted.

## Our calls (for Fernando to check while reading)
- The day search starts 2 weeks ahead (the existing `window_min_days`), or tomorrow when the due date is closer.
- The gear check does not block until a gear source exists; cards say "Tools and gear: not checked yet".
- On Simpro UAT (no Whiteboard), the crew falls back to availability only and says so on the card.
- A client who asked for another date gets the new notice only, not a "visit moved" email as well.
- A visit still not approved 2 working days before the visit gets one warning card; staff decide.
- With no approval, a Travelling status gives an information card instead of an "on the way" draft.
- "Fire trip" is added to the urgent repair kind's keywords.

## Left to the builder
- Module boundaries, names, the exact ledger columns, and the order of migration steps (`SCHEMA_VERSION` goes up).
- Wording of cards and drafts, within the rules above and the existing card style.
- How the reading model is called (the existing review loop's runner is the model to follow).
- Test structure; the made-up day test (`tests/e2e/test_made_up_day.py`) is extended to walk one visit down each path.
