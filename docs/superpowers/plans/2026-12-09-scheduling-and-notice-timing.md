# Scheduling crew and notice timing Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Redmen Ops proposes a technician and a day for each new job (availability only), and the Client notice crew follows the notice timing table and the notes checks from Fernando's "Site notice operation" chart.

**Architecture:** Two pure decision modules (`watch/notice_timing.py`, `watch/availability.py`) and one notes reader (`watch/notes.py`) hold the rules; the crews only read Simpro through the existing read-only ports, decide with those modules, and post Hub cards. A new Scheduling crew and look are added to `app.py`; the Client notice crew's look and run use the timing plan; the Job board's "new job" card is retired.

**Tech Stack:** Python 3.12 (in Docker), Google ADK Hub kit (`redadair_hub_agent`), pydantic models, SQLite ledger, pytest (asyncio auto), ruff, mypy.

**Spec:** `docs/superpowers/specs/2026-12-09-scheduling-and-notice-timing-design.md` (read it first, including "Open questions (held by Fernando)": the four working rules are part of this build).

## Global Constraints
- Agents only read from Simpro. New Simpro reads go through `gateways/read_only.py` with only the columns the code reads. Never a job's `Notes` or a site's `PrivateNotes`.
- Phase 1 sends no email: drafts and notices are Hub cards only.
- Every value staff might change lives in `src/redmen_ops/rules/rules.v1.toml`.
- Card copy names roles ("staff", "the OSA", "the technician"), never people, and no developer wording.
- Made-up records follow Simpro's shapes and carry no "test", "demo" or "sample" labels.
- All dates are Sydney dates (`clock.SYDNEY`). Days are calendar days (working rule 4).
- Each working rule from the held questions is marked in the code with a one-line comment `# working rule N (held question, 9 Dec 2026)`.
- Run everything in Docker: `docker compose run --rm tests ...`. Suite, `ruff check .`, `ruff format --check .`, `mypy src` stay clean. The kit check (runbook line 203) stays READY TO DEPLOY.
- Commits: one line, Conventional Commits, lowercase; no attribution lines. Commit after each task.

## Review Focus
1. A visit booked today for tomorrow, from a job issued weeks ago: must give the "call before going" card, not a notice (working rule 1). Test in Task 2.
2. A notice day that lands on a Saturday or Sunday, with the visit on the Monday: must give the call card, not a weekend or same-day notice. Test in Task 2.
3. A site's notes containing a "no notices" phrase inside a longer sentence, in a different case, or split across HTML tags: must still be found, and the quoted line must not exceed 200 characters. Test in Task 3.
4. A job with no due date: proposals look 28 days ahead, never forever; a job whose due date is today or past: the "schedule by hand" card. Test in Task 5.
5. The Hub's first look only notes items: a visit whose call card would appear on the first look must still get it from the second look on. Test in Task 7.

---

### Task 1: Rules, models and reads

**Files:**
- Modify: `src/redmen_ops/rules/rules.v1.toml`, `src/redmen_ops/rules/__init__.py`
- Modify: `src/redmen_ops/domain/simpro_models.py` (Job), `src/redmen_ops/gateways/ports.py`, `src/redmen_ops/gateways/fixture_simpro.py`, `src/redmen_ops/gateways/read_only.py`, `src/redmen_ops/watch/assemble.py` (`_clean_job`)
- Test: `tests/unit/test_rules.py`, `tests/unit/test_simpro_models.py`, `tests/unit/test_fixture_gateways.py`, `tests/security/test_read_only.py`

**Interfaces:**
- Produces: `Rules` gains `notice: NoticeRules` and `scheduling: SchedulingRules` (frozen dataclasses in `rules/__init__.py`):
  - `NoticeRules(window_max_days: int = 28, window_min_days: int = 14, late_gap_days: int = 2, min_days_before_visit: int = 2, no_notice_phrases: tuple[str, ...], call_request_phrases: tuple[str, ...], quote_max_chars: int = 200)`
  - `SchedulingRules(technician_word: str = "Technician", working_days: tuple[int, ...] = (0, 1, 2, 3, 4), full_day_hours: float = 8.0, propose_count: int = 3, days_ahead_without_due: int = 28, waiting_stage: str = "Pending", issued_days_back: int = 14)`
- Produces: `Job.description: str` (alias `Description`, default `""`, HTML) and `Job.stage: str` (alias `Stage`, default `""`). `_clean_job` also cleans `description` with `safe_text`.
- Produces: `SimproReader.list_employees() -> list[StaffMember]` (archived included; callers filter). Fixture reader serves `employees.json`.

- [ ] **Step 1: Write the failing tests**
  - `test_rules.py::test_the_notice_and_scheduling_rules_load`: `load_rules().notice.window_max_days == 28`, `.window_min_days == 14`, `.late_gap_days == 2`, `.min_days_before_visit == 2`, `"no notices" in load_rules().notice.no_notice_phrases`, `"call before" in load_rules().notice.call_request_phrases`; `load_rules().scheduling.full_day_hours == 8.0`, `.propose_count == 3`, `.waiting_stage == "Pending"`, `.working_days == (0, 1, 2, 3, 4)`.
  - `test_simpro_models.py::test_a_job_keeps_its_description_and_stage`: a job record with `"Description": "<p>x</p>", "Stage": "Pending"` gives `job.description == "<p>x</p>"` and `job.stage == "Pending"`.
  - `test_fixture_gateways.py::test_the_employees_are_listed`: the fixture reader's `list_employees()` returns 9 records, ids `[12, 27, 28, 29, 30, 31, 32, 33, 34]`.
  - `test_read_only.py`: `check_request("GET", "/api/v1.0/companies/0/employees/", "ID,Name,Position,Archived")` passes; adding `PrimaryContact` to the columns raises `WriteRefused`; `jobs` allows `Description` and `Stage` and still refuses `Notes`.
- [ ] **Step 2: Run them and see them fail**: `docker compose run --rm tests pytest tests/unit/test_rules.py tests/unit/test_simpro_models.py tests/unit/test_fixture_gateways.py tests/security/test_read_only.py -q` — FAIL (missing attributes and route).
- [ ] **Step 3: Implement.** Rules file gets `[notice]` and `[scheduling]` tables with the values above and these phrase lists (lower case, matched case-blind): `no_notice_phrases = ["no notice", "no notices", "do not notify", "don't notify", "no need to notify", "does not want a notice", "doesn't want a notice"]`, `call_request_phrases = ["call before", "phone before", "ring before", "call on approach", "phone on approach", "call ahead", "minutes before arrival", "minutes before attending"]`. Add the `employees` route (`_PREFIX + r"employees/"`) with columns `ID, Name, Position, Archived`; add `Description` and `Stage` to `jobs`. Keep the comment that a job's `Notes` is never read.
- [ ] **Step 4: Run the tests again** — PASS. Then the whole suite: `docker compose run --rm tests` — PASS.
- [ ] **Step 5: Commit** `feat(rules): add notice timing and scheduling rules and the reads they need`

### Task 2: The notice timing plan

**Files:**
- Create: `src/redmen_ops/watch/notice_timing.py`
- Modify: `src/redmen_ops/store/ledger.py` (new table and method)
- Test: `tests/unit/test_notice_timing.py`, `tests/unit/test_ledger.py`

**Interfaces:**
- Consumes: `NoticeRules` (Task 1).
- Produces:
  - `class NoticeWhen(StrEnum): WAIT = "wait"; SEND = "send"; TOO_LATE = "too_late"`
  - `@dataclass(frozen=True) class NoticePlan: when: NoticeWhen; send_on: date | None` (`send_on` is None only for TOO_LATE)
  - `def plan_notice(issued: date | None, booked_seen: date, visit_day: date, today: date, rules: NoticeRules) -> NoticePlan`
  - `Ledger.booked_seen_on(schedule_id: int, today: date) -> date`: the first day Redmen Ops saw this visit booked (stored on first call, returned unchanged after).

- [ ] **Step 1: Write the failing tests** (`tests/unit/test_notice_timing.py`, rules from `load_rules().notice`; dates in Dec 2026 / Jan 2027; 28 Dec 2026 is a Monday):
  - `test_more_than_four_weeks_away_waits_until_four_weeks_before`: issued 1 Dec, seen 1 Dec, visit 15 Jan, today 10 Dec → `NoticePlan(WAIT, date(2026, 12, 18))`; same with today 18 Dec → `SEND`.
  - `test_two_to_four_weeks_away_sends_straight_away`: issued and seen 14 Dec (Mon), visit 7 Jan, today 14 Dec → `NoticePlan(SEND, date(2026, 12, 14))`.
  - `test_exactly_28_and_exactly_14_days_send_straight_away`: issued/seen 14 Dec with visit 11 Jan (28 days) and with visit 28 Dec (14 days) → `SEND` on 14 Dec.
  - `test_under_two_weeks_sends_two_days_after_the_job_came_in`: issued/seen 21 Dec (Mon), visit 31 Dec, today 21 Dec → `NoticePlan(WAIT, date(2026, 12, 23))`; today 23 Dec → `SEND`.
  - `test_no_room_for_the_late_notice_is_too_late`: issued/seen 29 Dec, visit 31 Dec → `NoticePlan(TOO_LATE, None)` (send day would equal the visit day).
  - `test_booked_after_the_notice_day_is_worked_out_from_the_booking_day` (working rule 1): issued 1 Dec, seen 9 Dec, visit 14 Dec, today 9 Dec → `SEND` on 9 Dec (visit 5 days away); seen 9 Dec, visit 10 Dec → `TOO_LATE`.
  - `test_a_weekend_send_day_moves_to_monday` (working rule 4): issued/seen Thu 24 Dec, visit 4 Jan → late send day Sat 26 Dec → `send_on == date(2026, 12, 28)`.
  - `test_a_weekend_send_day_with_a_monday_visit_is_too_late`: issued/seen Thu 24 Dec, visit Mon 28 Dec → `TOO_LATE`.
  - `test_on_or_after_the_visit_day_is_too_late`: any plan with `today >= visit_day` → `TOO_LATE`.
  - `test_ledger.py::test_booked_seen_on_keeps_the_first_day`: `booked_seen_on(1, d1) == d1`, then `booked_seen_on(1, d2) == d1`, survives reopening the ledger file.
- [ ] **Step 2: Run them and see them fail**: `docker compose run --rm tests pytest tests/unit/test_notice_timing.py tests/unit/test_ledger.py -q` — FAIL (module missing).
- [ ] **Step 3: Implement `plan_notice`** in this order (base = `issued` or, when None, `booked_seen`; gap = `(visit_day - base).days`):
  ```
  if gap > window_max_days:        send_on = visit_day - window_max_days
  elif gap >= window_min_days:     send_on = base
  else:                            send_on = base + late_gap_days
  if booked_seen > send_on:        # working rule 1
      send_on = booked_seen if (visit_day - booked_seen).days >= min_days_before_visit else None
  if send_on is a Saturday/Sunday: send_on = next Monday      # working rule 4
  if send_on is None or send_on >= visit_day or today >= visit_day: TOO_LATE
  elif today < send_on: WAIT(send_on) else SEND(send_on)
  ```
  Add the `booked_seen (schedule_id INTEGER PRIMARY KEY, day TEXT NOT NULL)` table to the ledger schema and `booked_seen_on` (same INSERT OR IGNORE pattern as `first_seen_day`).
- [ ] **Step 4: Run the tests again** — PASS; whole suite PASS.
- [ ] **Step 5: Commit** `feat(notice): add the notice timing plan`

### Task 3: Reading the notes for "no notices" and call requests

**Files:**
- Create: `src/redmen_ops/watch/notes.py`
- Test: `tests/unit/test_notes.py`

**Interfaces:**
- Consumes: `NoticeRules` (Task 1), `Visit.access_notes` (already cleaned site public notes), `Visit.job.description` (cleaned in Task 1).
- Produces:
  - `def find_line(texts: Sequence[str], phrases: Sequence[str], max_chars: int) -> str | None`: the first sentence (split on `.`, `!`, `?` and line breaks) in the texts, in order, that contains any phrase case-blind; whitespace collapsed; cut to `max_chars` with a trailing `…` when longer; None when nothing matches.
  - `def no_notice_line(visit: Visit, rules: NoticeRules) -> str | None` and `def call_request_line(visit: Visit, rules: NoticeRules) -> str | None`: `find_line([visit.access_notes, visit.job.description], ...)`.

- [ ] **Step 1: Write the failing tests**
  - `test_a_no_notice_line_is_found_in_a_longer_sentence_any_case`: `find_line(["Report to reception. The client wants NO NOTICES before visits. Park at rear."], rules.no_notice_phrases, 200) == "The client wants NO NOTICES before visits"`.
  - `test_the_job_description_is_read_after_the_site_notes`: site notes without a phrase, description `"Please call before arriving"` → `"Please call before arriving"` from `call_request_line`.
  - `test_nothing_found_gives_none`.
  - `test_a_long_line_is_cut_to_the_limit`: a 400-character matching sentence → length 200, ends with `…`.
  - `test_html_already_removed_text_split_by_tags_still_matches`: `visit_at`-built visit whose description was `"<p>No</p><p>notices please</p>"` → the cleaned text still yields a match for `"no notices"` (assert on `safe_text` output joined with a space; if `clean_text` drops the space, join paragraph tags with a space in `_clean_job`).
- [ ] **Step 2: Run them and see them fail**: `docker compose run --rm tests pytest tests/unit/test_notes.py -q` — FAIL.
- [ ] **Step 3: Implement** `find_line`, `no_notice_line`, `call_request_line` with the signatures above.
- [ ] **Step 4: Run the tests again** — PASS.
- [ ] **Step 5: Commit** `feat(notice): read the notes for no-notice and call-request lines`

### Task 4: Made-up records for the new cases

**Files:**
- Modify: `src/redmen_ops/fixtures/simpro/jobs.json`, `schedules.json`, `activity_schedules.json`
- Test: `tests/unit/test_fixtures.py`

**Interfaces:**
- Produces (dates as written in the files; they shift with the anchor, base day Mon 28 Dec 2026):
  - Job 20418 description gains: "Please call the site contact 30 minutes before arrival." (a call request on a same-day visit).
  - New job 20429 "Monthly fire detection test", site 3398, issued 2026-12-14, due 2027-01-29, Stage Pending, description "<p>Monthly AS 1851 routine service. The client has asked for no notices before visits.</p>", technician Grace Tolliver (34); new schedule 48223 for it on 2027-01-12, reference `20429-31571`, 1.5 h, DateModified 2026-12-14.
  - New activity schedule 48379: Owen Patel (29), 2026-12-29, Annual Leave (so the first proposed day for job 20426 excludes him).
  - Jobs 20426, 20427, 20428 stay with no technician (the Scheduling crew's made-up work).
- No other record changes. Because 20429 is now taken, the cops tool's next job id in `tests/unit/test_cops_tool.py` becomes 20430: update that expectation in this task.

- [ ] **Step 1: Write the failing test** `test_fixtures.py::test_the_new_records_load`: `load_fixture_set(FIXTURES, BASE_DAY)` has job 20429 with stage "Pending", schedule 48223 on 2027-01-12, activity 48379 on 2026-12-29 for staff 29, and job 20418's description contains "call the site contact".
- [ ] **Step 2: Run it and see it fail.**
- [ ] **Step 3: Add the records**, copying the shape of the nearest existing record of each kind (every field present, same order).
- [ ] **Step 4: Run the test, then the whole suite.** Expected: the new test passes; other failures are only counts of jobs or schedules (for example "12 jobs" on the board becomes 13). Update those counts in the failing tests and nothing else.
- [ ] **Step 5: Commit** `test(fixtures): add made-up records for scheduling and notice timing`

### Task 5: Availability and the proposal

**Files:**
- Create: `src/redmen_ops/watch/availability.py`
- Test: `tests/unit/test_availability.py`

**Interfaces:**
- Consumes: `SchedulingRules` (Task 1), `SimproReader.list_employees`, `list_schedules`, `list_activity_schedules`; `is_real_technician` (`watch/events.py`).
- Produces:
  - `@dataclass(frozen=True) class Candidate: staff_id: int; name: str; booked_hours: float`
  - `@dataclass(frozen=True) class Proposal: job_id: int; day: date | None; candidates: tuple[Candidate, ...]` (`day` None means nobody is free in the range)
  - `Check = Callable[[StaffMember, date, DayLoad], bool]` with `@dataclass(frozen=True) class DayLoad: booked_hours: float; absent: bool`
  - `CHECKS: tuple[Check, ...] = (is_available,)` and `def is_available(staff: StaffMember, day: date, load: DayLoad, rules: SchedulingRules) -> bool` (bound with the rules via `functools.partial` where `CHECKS` is used). Comment: skills, tools and gear, and certificates and licences are added to `CHECKS` once the Whiteboard list exists.
  - `async def propose(job: Job, today: date, deps: Deps) -> Proposal`

- [ ] **Step 1: Write the failing tests** (a small in-test fake reader implementing `list_employees`, `list_schedules`, `list_activity_schedules`; one test on the real fixtures):
  - `test_the_earliest_working_day_with_someone_free_is_proposed`: today Mon 28 Dec, due 15 Jan → day Tue 29 Dec.
  - `test_up_to_three_technicians_fewest_hours_first_then_by_name`.
  - `test_leave_or_any_absence_makes_a_technician_unavailable`: an activity schedule of any name that day removes them.
  - `test_a_full_day_makes_a_technician_unavailable`: booked hours ≥ 8.0.
  - `test_only_employees_named_technicians_and_not_archived_are_proposed`: the OSA (position "Operations Support Administrator") and an archived technician never appear; contractors are not listed by `list_employees`.
  - `test_weekends_are_skipped`: today Fri, the first candidate day is Monday.
  - `test_no_due_date_looks_28_days_ahead` and `test_a_due_date_today_or_past_gives_no_day`: `Proposal.day is None`, `candidates == ()`.
  - `test_nobody_free_gives_no_day`.
  - `test_the_made_up_job_20426_skips_daniel_and_owen_on_the_29th`: fixtures at 28 Dec → day 29 Dec, Daniel Reyes (27) and Owen Patel (29) not among the candidates.
- [ ] **Step 2: Run them and see them fail**: `docker compose run --rm tests pytest tests/unit/test_availability.py -q` — FAIL.
- [ ] **Step 3: Implement.** Candidate days: from `today + 1` while `<= (job.due_date or today + days_ahead_without_due)`, weekday in `working_days`. Read schedules once for the whole range; booked hours = sum of `blocks` `hrs` of type "job" schedules for that staff id on that day. Absence: any `list_activity_schedules(staff.id, day)` record. The first day with at least one technician passing every check wins; sort by `(booked_hours, name)`, keep `propose_count`.
- [ ] **Step 4: Run the tests again** — PASS.
- [ ] **Step 5: Commit** `feat(scheduling): propose a technician and a day by availability`

### Task 6: The Scheduling crew, its card and its look

**Files:**
- Create: `src/redmen_ops/crews/scheduling.py`
- Modify: `src/redmen_ops/cards.py` (new `schedule_card`), `src/redmen_ops/app.py` (crew and look), `src/redmen_ops/crews/job_board.py` (retire `new_job`), `src/redmen_ops/devtools/play.py` (register the crew), `src/redmen_ops/devtools/cops.py` only if its output names `new_job`
- Test: `tests/unit/test_scheduling_crew.py`, `tests/unit/test_job_board_crew.py`, `tests/unit/test_cops_tool.py`, `tests/contract/test_hub_app.py`

**Interfaces:**
- Consumes: `propose` and `Proposal` (Task 5), `job_lines`/`JobState` (`watch/jobs.py`), `SchedulingRules`.
- Produces:
  - `scheduling.KEY = "scheduling"`; refs `schedule:<job_id>` (regex `schedule:(\d{1,10})`).
  - `async def find() -> list[dict[str, str]]`: from the second read on (`ledger.earlier_finds(KEY) > 0`), one item `{"job": "schedule:<id>", "why": "A job waiting for a technician"}` per job with `JobState.NOT_SCHEDULED`, `job.stage == rules.scheduling.waiting_stage`, and `date_issued` within `issued_days_back` days of today (working rule 2), in job-number order. On the first read it returns `[]`.
  - `async def run(job: CrewJob) -> CrewResult`: claims `ledger.claim(job_id, "schedule_proposal")` (released on failure); posts `schedule_card`; returns `CrewResult("done", ..., fingerprint=job.job)`. A job that now has a technician: no card, `CrewResult("done", "A technician is already booked on this job.")`.
  - `def schedule_card(job: Job, site_name: str, proposal: Proposal) -> None` in `cards.py`: card id `schedule-<job_id>`, `job=str(job.id)`, no actions, icon `"decide"`.
- Exact card copy (spec):
  - With a day — title `Proposed technician: <site name>`; facts `Job` (job name), `Due` (`format_day` or "No due date"), `Proposed day` (`format_day(day)`), one `Technician` fact per candidate `"<name> (<h> h already booked)"`, `Checked` = "Who is free that day", `Not checked yet` = "Skills, tools and gear, certificates and licences" (tone `warn`), `Next` = "Staff book the visit in Simpro. Redmen Ops does not book it."
  - With no day — title `Schedule by hand: <site name>`; facts `Job`, `Due`, `Why` = "Nobody is free before the due date.", `Next` = "Schedule this job by hand in Simpro."
- Hub declarations: crew `key="scheduling"`, `name="Scheduling crew"`, `job="Proposes a technician and a day for each new job; staff book it"`, `input={"job": "the job"}`; look `("scheduling", "jobs waiting for a technician", scheduling.find)`; Simpro data line adds "technicians".
- Job board: `new_job` refs and the "A new job with no technician booked" item are removed from `find` and `run`; `job:<id>` stays.

- [ ] **Step 1: Write the failing tests**
  - `test_scheduling_crew.py`: `test_the_first_read_gives_nothing`, `test_the_next_read_lists_the_three_waiting_jobs` (`["schedule:20426", "schedule:20427", "schedule:20428"]`), `test_a_job_issued_more_than_14_days_ago_or_not_pending_is_not_listed` (via a handed-over job record), `test_the_card_proposes_a_day_and_technicians` (exact title and every fact above for 20426), `test_the_card_says_to_schedule_by_hand_when_nobody_is_free`, `test_a_job_is_proposed_once` (second run → done, no card), `test_a_job_already_booked_gets_no_card`, `test_a_failure_gives_the_claim_back`, `test_a_bad_reference_gives_failed`, `test_no_card_holds_contact_details`.
  - `test_job_board_crew.py` / `test_cops_tool.py`: a job handed over by the cops tool (id 20430, see Task 4) is listed by the Scheduling crew's `find` as `schedule:20430`, and the Job board's `find` no longer yields any `new_job:` item.
  - `test_hub_app.py`: the crew keys and looks include `"scheduling"` (look every 10 minutes); the kit check still passes.
- [ ] **Step 2: Run them and see them fail.**
- [ ] **Step 3: Implement** the crew, the card, the Hub declarations and the Job board change.
- [ ] **Step 4: Run the tests, the whole suite and the kit check** (runbook line 203) — PASS, READY TO DEPLOY.
- [ ] **Step 5: Commit** `feat(scheduling): add the scheduling crew and retire the new job card`

### Task 7: Notice timing and the notes checks in the Client notice crew

**Files:**
- Modify: `src/redmen_ops/domain/job_ref.py`, `src/redmen_ops/crews/client_notice.py`, `src/redmen_ops/cards.py`
- Test: `tests/unit/test_client_notice_crew.py`, `tests/unit/test_booked_earlier.py`, `tests/unit/test_job_ref.py`, `tests/unit/test_cards.py`

**Interfaces:**
- Consumes: `plan_notice`, `NoticeWhen` (Task 2), `Ledger.booked_seen_on` (Task 2), `no_notice_line`, `call_request_line` (Task 3).
- Produces:
  - `job_ref.CALL_AHEAD = "call_ahead"` and `job_ref.CALL_EARLIER = "call_earlier"`, both accepted by `JobRef.parse` (no day).
  - `client_notice.notice_plan(visit: Visit, deps: Deps) -> NoticePlan`: `plan_notice(visit.job.date_issued, deps.ledger.booked_seen_on(sid, today), visit.visit_day, today, deps.rules.notice)` — the one function the look and the run share.
  - `cards.no_notices_card(visit: Visit, line: str) -> None`: id `no-notices-<sid>`, title `No notice email: <site name>`, facts `visit_facts` + `Why` = "The client asked for no notices." + `Found in the notes` = line; one action `{"label": "Draft the notice anyway", "value": "draft_anyway"}` (same dict shape as `REVIEW_ACTIONS`); icon `"decide"`.
  - `cards.call_ahead_card(visit: Visit, line: str | None) -> None`: id `call-<sid>`, title `Call before going: <site name>`, facts `visit_facts` + `Why` = "It is too late for a notice email." + `Next` = "The technician or the OSA should call the client before going." + `Call request in the notes` = line or "None found"; no actions; icon `"info"`.
- Behaviour:
  - **Look:** an ASSIGNED event gives `<sid>:visit_notice` only when `notice_plan` is SEND, `<sid>:call_ahead` when TOO_LATE, nothing when WAIT. From the second read on, the booked-earlier pass gives `<sid>:booked_earlier` for SEND and `<sid>:call_earlier` for TOO_LATE when that visit's `visit_notice` / `call_ahead` claim is not held.
  - **Run, visit notice (and booked_earlier):** recheck `notice_plan`; WAIT → done, no card; TOO_LATE → post the call card instead (claim `call_ahead`). If `no_notice_line` finds a line and claim `notices_wanted` is not held → claim `no_notices`, post `no_notices_card`, done, no draft. Otherwise draft as today.
  - **Run, call_ahead / call_earlier:** claim `call_ahead` once; post `call_ahead_card(visit, call_request_line(...))`.
  - **Decision `draft_anyway` on `no-notices-<sid>`:** claim `notices_wanted`, then draft the visit notice as normal (claim `visit_notice`).
  - **Working rule 3:** a `visit_moved` run with no `visit_notice` draft in the ledger → done, "No \"visit moved\" email: the client was never sent a notice for this visit." An `on_the_way` or `visit_moved` run where `no_notice_line` finds a line and `notices_wanted` is not held → done, "No email: the client asked for no notices."

- [ ] **Step 1: Write the failing tests** (made-up day at 28 Dec unless noted):
  - `test_find_gives_a_notice_only_on_its_send_day`: 48217 (visit 11 Jan, job issued 20 Nov, first seen 28 Dec) → `48217:visit_notice` listed (working rule 1 recompute).
  - `test_find_gives_a_call_card_for_a_same_day_visit`: 48213 → `48213:call_ahead`, no `48213:visit_notice`.
  - `test_find_waits_for_a_visit_more_than_four_weeks_away` (fake clock earlier so 48223 is > 28 days away) → no item for 48223.
  - `test_a_no_notices_line_stops_the_draft_and_shows_the_line`: run `48223:visit_notice` at a date when it is SEND → one card id `no-notices-48223`, `Found in the notes` = "The client has asked for no notices before visits", nothing saved as a draft.
  - `test_draft_the_notice_anyway_drafts_it`: decision `draft_anyway` on `no-notices-48223` → a `visit_notice-48223` card with the file.
  - `test_the_call_card_quotes_the_call_request`: run `48214:call_ahead` (job 20418) → `Call request in the notes` = "Please call the site contact 30 minutes before arrival".
  - `test_the_call_card_says_none_found`: run `48216:call_ahead` → "None found".
  - `test_a_call_card_is_posted_once`.
  - `test_a_moved_visit_with_no_notice_gets_no_email` and `test_an_opted_out_client_gets_no_on_the_way_email` (working rule 3).
  - `test_job_ref.py`: `JobRef.parse("48213:call_ahead")` and `"48213:call_earlier"` parse; `"48213:call_ahead:2026-12-28"` is refused.
  - `test_booked_earlier.py`: from the second read on, a TOO_LATE visit gives `<sid>:call_earlier` and a SEND visit `<sid>:booked_earlier`; neither on the first read.
  - Existing tests that draft `48213:visit_notice` directly: move them to 48217 (the made-up visit that is now sent a notice), keeping each test's assertions.
- [ ] **Step 2: Run them and see them fail**: `docker compose run --rm tests pytest tests/unit/test_client_notice_crew.py tests/unit/test_booked_earlier.py tests/unit/test_job_ref.py tests/unit/test_cards.py -q`.
- [ ] **Step 3: Implement** the refs, `notice_plan`, the two cards, the look and run changes and the `draft_anyway` branch in `on_decision`. Release every claim taken when nothing was posted (same `finally` pattern as today).
- [ ] **Step 4: Run the tests and the whole suite** — PASS.
- [ ] **Step 5: Commit** `feat(notice): follow the notice timing and the notes in the client notice crew`

### Task 8: The made-up day, the documents and the final checks

**Files:**
- Modify: `tests/e2e/test_made_up_day.py`, `tests/e2e/test_asking_again.py`, `tests/e2e/test_play.py` (only where they assume a notice for a same-day visit or the `new_job` card)
- Modify: `README.md`, `docs/architecture.md`, `docs/runbook.md`, `docs/test-results.md`, `CHANGELOG.md` (0.2.0), `CLAUDE.md` (Progress row)

**Interfaces:**
- Consumes: everything above.

- [ ] **Step 1: Run the made-up day**: `docker compose run --rm tests pytest tests/e2e -q`. Expected now: failures only where a same-day visit expected a `visit_notice-*` card or where `new_job` was expected.
- [ ] **Step 2: Update the expectations** to the new behaviour: same-day visits show `call-<sid>` cards; 48217 shows the visit notice; the three waiting jobs show `schedule-<id>` cards; the notice decision tests that used 48213 use 48217. Every other expectation stays as it is.
- [ ] **Step 3: Run everything**: the suite, `ruff check .`, `ruff format --check .`, `mypy src`, and the kit check (runbook line 203). All clean; kit check READY TO DEPLOY.
- [ ] **Step 4: Update the documents**: architecture (the Scheduling crew, the timing plan, the notes checks, the new reads, the four working rules), runbook (switching the Scheduling crew on in the Hub: Check for changes, Apply, set its trust level), README (six crews), test results (counts), changelog 0.2.0, `CLAUDE.md` Progress row for 9 Dec (built; what Fernando must do in the Hub; the made-up day now shows call cards for same-day visits).
- [ ] **Step 5: Commit** `docs: record the scheduling crew and notice timing`
