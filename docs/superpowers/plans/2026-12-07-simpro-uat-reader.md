# Simpro UAT Reader Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let Redmen Ops read a past day of real visits from Simpro UAT instead of the made-up records, chosen by one setting, with every existing guard still on.

**Architecture:** A second `SimproReader` (`UatSimpro`) sits behind the existing port. It calls Redadair's MCP server through a small client that allows four read tools and nothing else, and a set of pure functions turns the server's records into the Simpro models the crews already use. The hand-driven clock starts at 07:00 on a chosen past day (the replay day), and the reader shows only what had happened by the clock's "now", the same as the made-up reader does. No crew, card or Captain code changes.

**Tech Stack:** Python 3.12 (in containers), httpx, pydantic, pytest, ruff, mypy. No new dependency.

**Spec:** `CLAUDE.md`, sections "Simpro UAT (Fernando, 4 Dec 2026)", "Simpro UAT is connected, and it is Phase 1 (Fernando, 7 Dec 2026)" and "Simpro read-only rule". The record shapes of the server are in the Reference section at the end of this plan (measured on 7 Dec 2026).

## Global Constraints

- Read only. The client may call exactly these tools: `simprouat_list_schedules`, `simprouat_get_job`, `simprouat_get_site`, `simprouat_get_job_timeline`. Anything else is refused in code before a request is made.
- The only host is `mcp.redadair.com.au`, over `https`.
- Nothing is emailed and no sending code is added. No client email address or phone number from UAT is ever held: a UAT job has no contact (`site_contact` and `customer_contact` are `None`).
- UAT clients are real. Nothing read from UAT goes into git, logs, test files or documents. Tests use made-up records in the server's shapes.
- The key (`SIMPRO_UAT_MCP_KEY`) is a `SecretStr`, never logged, never in an error message, never in git.
- The made-up records stay the default (`REDMEN_OPS_DATA_SOURCE=fixture`) and behave exactly as before; the whole existing suite must still pass.
- Python runs in containers only: `docker compose run --rm tests <command>`.
- Users never see developer wording. Made-up records carry no labels such as "demo" or "test".
- Commits: one line, Conventional Commits, lowercase, imperative, no body, no attribution.

## Review Focus

1. A Mobile Status entry holding two statuses in one message ("... Completed (15:58) Mobile status set to Onsite (15:51)"): both must become status records, each with its own time. Test in Task 3.
2. A status the crews do not know ("End Of Day", "Follow Up Required"): it must pass through as a record and raise no event and no error. Test in Task 4.
3. A job with two technicians on the same day: each technician's statuses, note and signature must go to that technician's visit only. Test in Task 3.
4. The server is slow, down, or answers "Not permitted": the look must fail with a plain sentence and no key or record text in the log; the next look must work again. Test in Task 2.
5. Switching the data source while an old ledger exists: the service must refuse to start with a plain sentence telling the person to remove the data volume, because the ledger's visit numbers belong to the other source. Test in Task 5.

---

## File Structure

| File | Responsibility |
|---|---|
| `src/redmen_ops/settings.py` (modify) | Accepts `simpro_uat` as a data source and reads its five settings |
| `src/redmen_ops/gateways/mcp_client.py` (create) | The read-only caller of the MCP server: tool allow-list, host check, errors that leak nothing |
| `src/redmen_ops/gateways/uat_translate.py` (create) | Pure functions: server records to `Schedule`, `Job`, `Site`, `MobileStatusLog`, `WorkOrder`, `MobileSignatures` |
| `src/redmen_ops/gateways/uat_simpro.py` (create) | `UatSimpro` (the `SimproReader`) and `UatForms` (always no form) |
| `src/redmen_ops/gateways/factory.py` (modify) | Builds the readers for the chosen source; keeps a marker of which source made the data |
| `tests/helpers_uat.py` (create) | Made-up server records and a fake MCP transport for tests |
| `.env.example`, `docker-compose.yml`, `docs/runbook.md`, `docs/security.md`, `docs/architecture.md`, `CHANGELOG.md` (modify) | Settings and how to run a replay |

---

### Task 1: Settings for the Simpro UAT source

**Files:**
- Modify: `src/redmen_ops/settings.py`
- Modify: `.env.example`
- Test: `tests/unit/test_settings.py` (add to the existing file)

**Interfaces:**
- Produces, on `Settings`: `data_source: Literal["fixture", "simpro_uat"]`, `simpro_uat_url: str`, `simpro_uat_key: SecretStr`, `simpro_uat_company: int`, `replay_day: date | None`, `uat_max_visits: int`.
- Environment names: `REDMEN_OPS_DATA_SOURCE`, `SIMPRO_UAT_MCP_URL`, `SIMPRO_UAT_MCP_KEY`, `REDMEN_OPS_UAT_COMPANY` (default `1`), `REDMEN_OPS_REPLAY_DAY` (ISO date), `REDMEN_OPS_UAT_MAX_VISITS` (default `10`, allowed 1 to 50).

- [ ] **Step 1: Write the failing tests**

```python
UAT = {"REDMEN_OPS_DATA_SOURCE": "simpro_uat", "SIMPRO_UAT_MCP_URL": "https://mcp.redadair.com.au/simprouat/mcp",
       "SIMPRO_UAT_MCP_KEY": "k" * 40, "REDMEN_OPS_REPLAY_DAY": "2024-11-20"}

def test_uat_source_reads_its_settings():
    s = load_settings(UAT)
    assert (s.data_source, s.simpro_uat_company, s.replay_day, s.uat_max_visits) == ("simpro_uat", 1, date(2024, 11, 20), 10)
    assert "k" * 40 not in repr(s)

def test_fixture_stays_the_default_and_needs_no_uat_setting():
    s = load_settings({})
    assert s.data_source == "fixture" and s.replay_day is None

@pytest.mark.parametrize("change, words", [
    ({"SIMPRO_UAT_MCP_KEY": ""}, "SIMPRO_UAT_MCP_KEY"),
    ({"REDMEN_OPS_REPLAY_DAY": ""}, "REDMEN_OPS_REPLAY_DAY"),
    ({"REDMEN_OPS_REPLAY_DAY": "20 Nov"}, "REDMEN_OPS_REPLAY_DAY"),
    ({"SIMPRO_UAT_MCP_URL": "http://mcp.redadair.com.au/simprouat/mcp"}, "https"),
    ({"SIMPRO_UAT_MCP_URL": "https://example.com/simprouat/mcp"}, "mcp.redadair.com.au"),
    ({"REDMEN_OPS_UAT_MAX_VISITS": "0"}, "REDMEN_OPS_UAT_MAX_VISITS"),
    ({"REDMEN_OPS_UAT_MAX_VISITS": "51"}, "REDMEN_OPS_UAT_MAX_VISITS"),
    ({"REDMEN_OPS_DATA_SOURCE": "simpro"}, "REDMEN_OPS_DATA_SOURCE"),
])
def test_unsafe_uat_settings_stop_the_start(change, words):
    with pytest.raises(SettingsError) as err:
        load_settings({**UAT, **change})
    assert words in str(err.value) and "k" * 40 not in str(err.value)
```

- [ ] **Step 2: Run them and see them fail**

Run: `docker compose run --rm tests pytest tests/unit/test_settings.py -q`
Expected: the new tests FAIL (the existing test that expects "must be 'fixture' in Phase 1" is updated in step 3 to expect the new message for an unknown source).

- [ ] **Step 3: Extend `Settings` and `load_settings`**

The UAT settings are read and checked only when the source is `simpro_uat`; with `fixture` they are empty, `1`, `None` and `10`. Message for an unknown source: `REDMEN_OPS_DATA_SOURCE must be 'fixture' or 'simpro_uat'`.

- [ ] **Step 4: Add the six names to `.env.example`** with `REDMEN_OPS_DATA_SOURCE=fixture` kept, the key empty and a comment line saying the key is personal and never committed.

- [ ] **Step 5: Run the tests, ruff and mypy; all pass**

Run: `docker compose run --rm tests pytest tests/unit/test_settings.py -q` then `ruff check .` and `mypy src` the same way.

- [ ] **Step 6: Commit** `feat: accept simpro uat as a data source in the settings`

---

### Task 2: The read-only MCP client

**Files:**
- Create: `src/redmen_ops/gateways/mcp_client.py`
- Create: `tests/helpers_uat.py` (the fake transport only, in this task)
- Test: `tests/security/test_mcp_client.py`

**Interfaces:**
- Produces:
  - `ALLOWED_TOOLS: frozenset[str]` (the four names in Global Constraints)
  - `class ToolRefused(Exception)` (nothing was sent), `class McpError(Exception)` (the server failed or refused)
  - `class McpReader:` `__init__(self, url: str, key: SecretStr, company_id: int, transport: httpx.AsyncBaseTransport | None = None)`; `async def call(self, tool: str, **arguments: object) -> dict[str, Any]`
- `tests/helpers_uat.py` produces `class FakeMcp(httpx.AsyncBaseTransport)` built from `dict[tuple[str, frozenset], dict]` or a callable `(tool, arguments) -> dict`; it records every request in `.requests` and can be told to answer with an HTTP status, a JSON-RPC error, an `isError` tool result, or an event-stream body.

- [ ] **Step 1: Write the failing tests**

```python
async def test_a_read_returns_the_structured_content():
    fake = FakeMcp(lambda tool, args: {"schedules": [], "page": {"has_more": False}})
    reader = McpReader(URL, SecretStr("k" * 40), 1, transport=fake)
    assert await reader.call("simprouat_list_schedules", date_from="2024-11-20", date_to="2024-11-20") == {"schedules": [], "page": {"has_more": False}}
    sent = fake.requests[0]
    assert sent.headers["authorization"] == "Bearer " + "k" * 40
    assert json.loads(sent.content)["params"]["arguments"]["company_id"] == 1

@pytest.mark.parametrize("tool", ["simprouat_get_job_costing", "simprouat_search_jobs", "simpro_get_job", "xero_list_invoices", ""])
async def test_a_tool_off_the_list_is_refused_before_any_request(tool):
    fake = FakeMcp(lambda *_: {})
    with pytest.raises(ToolRefused):
        await McpReader(URL, SecretStr("k" * 40), 1, transport=fake).call(tool)
    assert fake.requests == []

async def test_confirm_and_company_cannot_be_passed_by_a_caller():
    for bad in ({"confirm": True}, {"company_id": 8}):
        with pytest.raises(ToolRefused):
            await McpReader(URL, SecretStr("k" * 40), 1, transport=FakeMcp(lambda *_: {})).call("simprouat_get_job", job_id=1, **bad)

@pytest.mark.parametrize("url", ["http://mcp.redadair.com.au/simprouat/mcp", "https://mcp.redadair.com.au.evil.example/x", "https://example.com/simprouat/mcp"])
def test_another_host_or_plain_http_is_refused(url):
    with pytest.raises(ToolRefused):
        McpReader(url, SecretStr("k" * 40), 1)

@pytest.mark.parametrize("answer", ["http_500", "http_401", "rpc_error", "tool_error_not_permitted", "not_json", "timeout"])
async def test_a_failure_says_nothing_secret(answer, caplog):
    fake = FakeMcp.failing(answer, body_text="Jane Citizen jane@example.com " + "k" * 40)
    with pytest.raises(McpError) as err:
        await McpReader(URL, SecretStr("k" * 40), 1, transport=fake).call("simprouat_get_job", job_id=1)
    for leak in ("k" * 40, "Jane", "jane@example.com"):
        assert leak not in str(err.value) and leak not in caplog.text

async def test_an_event_stream_answer_is_read():   # the server may answer as text/event-stream
    ...  # FakeMcp(..., as_event_stream=True) returns the same dict

async def test_a_redirect_is_not_followed():       # FakeMcp answers 302 to another host: McpError, one request only
    ...
```

- [ ] **Step 2: Run them and see them fail**

Run: `docker compose run --rm tests pytest tests/security/test_mcp_client.py -q`
Expected: FAIL, `mcp_client` does not exist.

- [ ] **Step 3: Implement `mcp_client.py`**

One JSON-RPC `tools/call` POST per call, headers `Authorization: Bearer <key>`, `Content-Type: application/json`, `Accept: application/json, text/event-stream`; timeout 30 s; `follow_redirects=False`. The result is `result.structuredContent`, else the JSON in `result.content[].text`. `McpError` messages are fixed sentences chosen by the kind of failure (for example "Simpro UAT did not answer", "Simpro UAT refused the request"); they never contain response text.

- [ ] **Step 4: Run the tests, ruff and mypy; all pass**

- [ ] **Step 5: Commit** `feat: add a read-only client for the simpro uat server`

---

### Task 3: Turning the server's records into Simpro models

**Files:**
- Create: `src/redmen_ops/gateways/uat_translate.py`
- Modify: `tests/helpers_uat.py` (add the made-up records: `SCHEDULES`, `JOBS`, `SITES`, `TIMELINES` in the shapes of the Reference section, for the day 2024-11-20, with invented names)
- Test: `tests/unit/test_uat_translate.py`

**Interfaces:**
- Produces (all pure, no I/O):
  - `schedule_of(record: dict) -> Schedule`
  - `job_of(record: dict) -> Job`
  - `site_of(record: dict) -> Site`
  - `statuses_of(events: list[dict], schedules: list[Schedule]) -> list[MobileStatusLog]`
  - `work_order_of(events: list[dict], schedule: Schedule) -> WorkOrder | None`
  - `signatures_of(events: list[dict], schedule: Schedule) -> tuple[MobileSignatures, datetime] | None` (the record and when the last signature was captured)
- Decisions the tests pin:
  - `Schedule.date_modified` is midnight of the visit day, Sydney time (the server gives no modified time). `Block.start_time` / `end_time` are `"HH:MM"` from the block's `start` / `end`.
  - `Job.site_contact` and `Job.customer_contact` are always `None`; `Job.tags` is `[]`. The job's `description`, `notes`, `total`, `customer` and `salesperson` are not kept.
  - `Site.public_notes` is the record's `public_notes` or `""`. The address is not kept.
  - A status belongs to the schedule of the same job, the same staff id and the same Sydney day as the entry; an entry that matches no schedule gives no record.
  - One "Mobile status set to X (HH:MM)" gives one `MobileStatusLog`: `status_name` X as written, `date_logged` the entry's day at HH:MM Sydney, `date_synced` the entry's `date`, `work_order = WorkOrderRef(id=<schedule id>, project_id=<job id>, cost_center_id=<schedule's>)`, `id` a stable number made from (schedule id, X, HH:MM) so the same press always has the same id.
  - The work order's id is the schedule's id. Its note is the "Work Order Description" entries then the "Work Order Technician Notes" entries by that technician on that day, in time order, joined by a blank line, HTML-escaped; `description_notes_customer_visible` is `False`; `date_modified` is the latest of those entries. With no such entry and no status for the schedule the result is `None`; with statuses but no note the note is `""` and `date_modified` is the first status time.
  - "Technician signature captured (HH:MM)" sets `technician="captured"`, "Customer signature captured (HH:MM)" sets `client="captured"`, for the technician and day of the entry.

- [ ] **Step 1: Write the failing tests**

```python
def test_a_schedule_keeps_its_ids_day_and_blocks():
    s = schedule_of({"id": 408846, "type": "job", "reference": "417525-251932", "job_id": 417525,
                     "staff": {"id": 1725, "name": "Liam Kerr"}, "date": "2024-11-20", "total_hours": 0.25,
                     "blocks": [{"start": "2024-11-20T16:00:00+11:00", "end": "2024-11-20T16:15:00+11:00", "hours": 0.25}]})
    assert (s.id, s.job_id, s.cost_center_id, s.staff.id, s.date) == (408846, 417525, 251932, 1725, date(2024, 11, 20))
    assert (s.blocks[0].start_time, s.blocks[0].end_time, s.blocks[0].hrs) == ("16:00", "16:15", 0.25)
    assert s.date_modified == datetime(2024, 11, 20, 0, 0, tzinfo=SYDNEY)

def test_a_job_holds_no_contact_no_money_and_no_notes():
    j = job_of(JOBS[417525])                       # the made-up record has a description with an email and a phone in it
    assert (j.site_contact, j.customer_contact, j.tags) == (None, None, [])
    assert "@" not in j.model_dump_json() and "total" not in j.model_dump_json()

def test_two_statuses_in_one_entry_become_two_records():
    ev = [{"type": "Mobile Status", "message": "Mobile status set to Completed (15:58) Mobile status set to Onsite (15:51)",
           "staff": {"id": 1725, "name": "Liam Kerr"}, "date": "2024-11-20T15:58:32+11:00"}]
    got = statuses_of(ev, [SCHEDULE_1725])
    assert [(s.status_name, s.date_logged.strftime("%H:%M")) for s in sorted(got, key=lambda s: s.date_logged)] == [("Onsite", "15:51"), ("Completed", "15:58")]
    assert {s.work_order.id for s in got} == {SCHEDULE_1725.id} and len({s.id for s in got}) == 2
    assert all(status_belongs_to(s, SCHEDULE_1725) for s in got)

def test_the_same_press_always_gets_the_same_id():
    first, again = statuses_of(EVENTS, SCHEDS), statuses_of(list(reversed(EVENTS)), SCHEDS)
    assert {(s.id, s.status_name, s.date_logged) for s in first} == {(s.id, s.status_name, s.date_logged) for s in again}
    assert len({s.id for s in first}) == len(first)

def test_each_technician_on_a_shared_job_gets_only_their_own():
    a, b = SCHEDULE_1725_SHARED, SCHEDULE_1731_SHARED          # same job 417527, same day, two technicians
    assert {s.staff.id for s in statuses_of(TIMELINES[417527], [a]) } == {1725}
    assert work_order_of(TIMELINES[417527], a).description_notes != work_order_of(TIMELINES[417527], b).description_notes
    assert signatures_of(TIMELINES[417527], b) is None          # only 1725 signed in the made-up record

def test_an_unknown_status_and_a_status_on_another_day_are_handled():
    ev = [{"type": "Mobile Status", "message": "Mobile status set to End Of Day (17:02)", "staff": {"id": 1725, "name": "Liam Kerr"}, "date": "2024-11-20T17:02:10+11:00"},
          {"type": "Mobile Status", "message": "Mobile status set to Onsite (09:00)", "staff": {"id": 1725, "name": "Liam Kerr"}, "date": "2024-11-22T09:00:05+11:00"}]
    assert [s.status_name for s in statuses_of(ev, [SCHEDULE_1725])] == ["End Of Day"]

def test_the_work_note_is_escaped_and_ordered():
    wo = work_order_of([E("Work Order Technician Notes", "<b>Panel</b> ok", "…T15:55:00+11:00"), E("Work Order Description", "Monthly test", "…T15:40:00+11:00")], SCHEDULE_1725)
    assert wo.id == SCHEDULE_1725.id and wo.description_notes == "Monthly test\n\n&lt;b&gt;Panel&lt;/b&gt; ok"
    assert wo.date_modified.strftime("%H:%M") == "15:55" and wo.description_notes_customer_visible is False

def test_a_message_that_is_not_a_status_gives_nothing():
    assert statuses_of([E("Mobile Status", "", "…"), E("Mobile Status", "Mobile status set to (aa:bb)", "…"), E("General Message", "Mobile status set to Onsite (09:00)", "…")], SCHEDS) == []
```

- [ ] **Step 2: Run them and see them fail**

Run: `docker compose run --rm tests pytest tests/unit/test_uat_translate.py -q`
Expected: FAIL, `uat_translate` does not exist.

- [ ] **Step 3: Implement the six functions**

The status pattern is `Mobile status set to (?P<name>[A-Za-z ]+?) \((?P<hh>\d{1,2}):(?P<mm>\d{2})\)`, applied with `finditer` to entries whose `type` is exactly `"Mobile Status"`.

- [ ] **Step 4: Run the tests, ruff and mypy; all pass**

- [ ] **Step 5: Commit** `feat: turn simpro uat records into the models the crews use`

---

### Task 4: The Simpro UAT reader

**Files:**
- Create: `src/redmen_ops/gateways/uat_simpro.py`
- Test: `tests/unit/test_uat_simpro.py`, `tests/e2e/test_uat_replay.py`

**Interfaces:**
- Consumes: `McpReader.call` (Task 2), the six functions of Task 3, `Clock`, `FakeMcp` and the made-up records of `tests/helpers_uat.py`.
- Produces:
  - `class UatSimpro:` `__init__(self, mcp: McpReader, clock: Clock, replay_day: date, max_visits: int)`; implements every method of `SimproReader` (`gateways/ports.py`).
  - `class UatForms:` `async def get_test_form(self, job_id: int, visit_date: date) -> None` (always `None`: the test form is in Redadair Forms, which is not connected).
- Rules, all against `clock.now()`:
  - **Which visits:** job schedules only (`type == "job"`). For each day, the first `max_visits` by (first block start, schedule id). `list_schedules(a, b)` asks the server only for the days of `[a, b]` that lie within `replay_day - 1 day` to `replay_day + 14 days`, in one request per at most 31 days, following `has_more`.
  - **A schedule that is not one of the kept visits does not exist** for `get_schedule`.
  - `list_jobs()` returns the jobs of the kept visits whose `date_issued` is on or before today's date by the clock (or missing).
  - `list_mobile_status(since)`: the statuses of the kept visits with `since <= date_synced <= now`.
  - `get_work_order(schedule)`: `None` until the visit has a visible status or note; the note is `""` until its `date_modified` has passed.
  - `get_signatures(work_order_id)`: `None` until the last signature's time has passed.
  - `list_attachments` returns `[]`; `list_activity_schedules` returns `[]` (photos and leave are not read in this version).
  - Each job's record, site and timeline are fetched once per process and kept in memory (UAT's past does not change). A failed fetch is not kept, so the next look tries again.

- [ ] **Step 1: Write the failing unit tests**

```python
def reader(now: str, max_visits: int = 10) -> tuple[UatSimpro, FakeMcp]:
    fake = FakeMcp(uat_answers)                    # answers from SCHEDULES / JOBS / SITES / TIMELINES
    clock = FixedClock(datetime.fromisoformat(now).replace(tzinfo=SYDNEY))
    return UatSimpro(McpReader(URL, SecretStr("k" * 40), 1, transport=fake), clock, date(2024, 11, 20), max_visits), fake

async def test_only_the_first_visits_of_the_day_are_kept():
    r, _ = reader("2024-11-20T07:00", max_visits=2)
    got = await r.list_schedules(date(2024, 11, 20), date(2024, 11, 20))
    assert [s.id for s in got] == FIRST_TWO_BY_START and all(s.type == "job" for s in got)
    assert await r.get_schedule(A_LATER_VISIT_ID) is None

async def test_nothing_has_happened_at_seven():
    r, _ = reader("2024-11-20T07:00")
    assert await r.list_mobile_status(datetime(2024, 11, 20, tzinfo=SYDNEY)) == []
    assert await r.get_work_order(SCHEDULE_1725) is None

async def test_the_day_unfolds_with_the_clock():
    r, _ = reader("2024-11-20T15:52")
    assert [s.status_name for s in await r.list_mobile_status(datetime(2024, 11, 20, tzinfo=SYDNEY))] == ["Onsite"]
    wo = await r.get_work_order(SCHEDULE_1725)
    assert wo is not None and wo.description_notes == "" and await r.get_signatures(wo.id) is None
    r, _ = reader("2024-11-20T16:30")
    wo = await r.get_work_order(SCHEDULE_1725)
    assert wo.description_notes and (await r.get_signatures(wo.id)).technician == "captured"

async def test_days_outside_the_replay_window_are_not_asked_for():
    r, fake = reader("2024-11-20T07:00")
    assert await r.list_schedules(date(2026, 12, 1), date(2026, 12, 20)) == []
    assert fake.requests == []

async def test_each_job_is_fetched_once_and_a_failure_is_tried_again():
    r, fake = reader("2024-11-20T16:30")
    for _ in range(3):
        await r.list_mobile_status(datetime(2024, 11, 20, tzinfo=SYDNEY))
    assert fake.count("simprouat_get_job_timeline") == len(KEPT_JOB_IDS)
    fake.fail_next("simprouat_get_job")
    with pytest.raises(McpError):
        await r.get_job(417525)
    assert (await r.get_job(417525)).id == 417525

async def test_only_the_four_tools_are_ever_called():
    r, fake = reader("2024-11-20T16:30")
    await exercise_every_reader_method(r)
    assert fake.tools_called() <= ALLOWED_TOOLS

async def test_no_forms_and_no_photos():
    r, _ = reader("2024-11-20T16:30")
    assert await UatForms().get_test_form(417525, date(2024, 11, 20)) is None
    assert await r.list_attachments(SCHEDULE_1725.id) == [] and await r.list_activity_schedules(1725, date(2024, 11, 20)) == []
```

- [ ] **Step 2: Run them and see them fail**

Run: `docker compose run --rm tests pytest tests/unit/test_uat_simpro.py -q`
Expected: FAIL, `uat_simpro` does not exist.

- [ ] **Step 3: Implement `UatSimpro` and `UatForms`**

- [ ] **Step 4: Run the unit tests; they pass**

- [ ] **Step 5: Write the failing end-to-end test** in `tests/e2e/test_uat_replay.py`, in the style of `tests/e2e/test_made_up_day.py`: build `Deps` with `UatSimpro` over `FakeMcp`, a temporary ledger, the hand-driven clock and the real rules, with the model off (`tests/no_model.py`). Move the clock through 07:00, 15:52, 16:30 and 20:00 and run the looks each time. Assert:

```python
assert kinds_of(cards_after("07:00")) == {"visit_notice"}             # visits booked earlier get their notice
assert "on_the_way" not in kinds_of(cards_after("15:52"))              # a status older than the limit drafts nothing
assert no_card_or_log_line_contains(("@", "0412 345 678", "k" * 40))   # the made-up records carry these in free text
assert every_draft_has_no_recipient()
assert unknown_status_raised_no_event("End Of Day")
assert service_report_outcome(SCHEDULE_1725) == "tells staff what is missing"   # no customer signature, no test form
```

- [ ] **Step 6: Run it; fix what it shows; the whole suite passes**

Run: `docker compose run --rm tests pytest -q`
Expected: every earlier test still passes (1281 before this plan) plus the new ones.

- [ ] **Step 7: Commit** `feat: add the simpro uat reader that replays a past day`

---

### Task 5: Choosing the source at start-up

**Files:**
- Modify: `src/redmen_ops/gateways/factory.py`
- Modify: `src/redmen_ops/__main__.py` (the start-up line names the source and, for UAT, the replay day)
- Modify: `docker-compose.yml` (pass the six settings through to both services that run the agent)
- Test: `tests/unit/test_factory.py` (add to the existing file)

**Interfaces:**
- Consumes: `Settings` (Task 1), `McpReader` (Task 2), `UatSimpro`, `UatForms` (Task 4).
- Produces: `SOURCE_FILE = "data-source.txt"`; `check_source(directory: Path, source: str) -> None`, which writes `fixture` or `simpro_uat:<replay day>` on the first start and raises `SettingsError("The saved data was made from another data source. Remove the data volume: docker compose down -v.")` when the file says something else. A data folder with a ledger and no such file counts as `fixture`.

- [ ] **Step 1: Write the failing tests**

```python
def test_the_uat_source_builds_the_uat_readers(tmp_path, monkeypatch):
    use_env(monkeypatch, {**UAT, "REDMEN_OPS_LEDGER_PATH": str(tmp_path / "ledger.sqlite3")})
    assert isinstance(factory.get_simpro(), UatSimpro) and isinstance(factory.get_forms(), UatForms)
    assert factory.get_clock().now() == datetime(2024, 11, 20, 7, 0, tzinfo=SYDNEY)
    assert (tmp_path / "data-source.txt").read_text().strip() == "simpro_uat:2024-11-20"

def test_the_fixture_source_is_unchanged(tmp_path, monkeypatch): ...      # FixtureSimpro, anchor file as before, marker "fixture"

@pytest.mark.parametrize("before, now", [("fixture", UAT), ("simpro_uat:2024-11-20", {}), ("simpro_uat:2024-11-20", {**UAT, "REDMEN_OPS_REPLAY_DAY": "2024-11-13"})])
def test_another_source_or_day_over_old_data_stops_the_start(before, now, tmp_path, monkeypatch): ...   # SettingsError with "docker compose down -v"

def test_an_old_data_folder_without_a_marker_counts_as_fixture(tmp_path, monkeypatch): ...
```

- [ ] **Step 2: Run them and see them fail**

- [ ] **Step 3: Implement the choice in `_build()`, `check_source`, the start-up line and the compose pass-through**

- [ ] **Step 4: Run the whole suite, ruff, ruff format --check and mypy; all pass**

- [ ] **Step 5: Commit** `feat: build the readers for the chosen data source and refuse mixed data`

---

### Task 6: Documents and the live read

**Files:**
- Modify: `docs/runbook.md` (a section "Replaying a day from Simpro UAT": the six settings, `docker compose down -v` first, how to move the clock, what is not available)
- Modify: `docs/security.md` (the MCP client's allow-list, the key, what is never kept from UAT)
- Modify: `docs/architecture.md` (the second reader in the gateway table)
- Modify: `CHANGELOG.md` (0.2.0), `CLAUDE.md` (Status and Progress)
- Create: `tests/live/test_uat_live.py`

- [ ] **Step 1: Write the live test**, skipped unless `REDMEN_OPS_LIVE_UAT=1`. It reads 20 November 2024 through the real server with `max_visits=3` and asserts shapes only: three schedules of type job, each job and site translate without error, at least one status record is produced, and every tool called is in `ALLOWED_TOOLS`. It prints counts only, never a record.

- [ ] **Step 2: Run it once with the real key**

Run: `docker compose run --rm -e REDMEN_OPS_LIVE_UAT=1 tests pytest tests/live/test_uat_live.py -q`
Expected: PASS. If a shape differs from the Reference section, fix the translation and its unit test, not the live test.

- [ ] **Step 3: Write the documents.** Every limit is stated plainly: no photos, no test form, no client contact, statuses only for the kept visits, UAT ends in January 2025.

- [ ] **Step 4: Run the whole suite, ruff, mypy and the Hub kit's own check; all pass**

- [ ] **Step 5: Commit** `docs: describe replaying a day from simpro uat`

- [ ] **Step 6 (with Fernando): replay in the Hub.** `docker compose down -v`, set `REDMEN_OPS_DATA_SOURCE=simpro_uat` and `REDMEN_OPS_REPLAY_DAY=2024-11-20` in `.env`, `docker compose up -d`, move the clock through the day, and read the cards together.

---

## Reference: the server's record shapes (measured 7 Dec 2026, company 1)

Tool results arrive as `result.structuredContent`. Dates are ISO 8601 with the Sydney offset.

```text
simprouat_list_schedules(date_from, date_to, page, page_size, company_id)      range of at most 31 days
  {"schedules": [{"id": int, "type": "job" | "activity", "reference": "<job id>-<cost center id>", "job_id": int,
                  "staff": {"id": int, "name": str}, "date": "YYYY-MM-DD", "total_hours": float,
                  "blocks": [{"start": iso, "end": iso, "hours": float}]}],
   "page": {"page": int, "page_size": int, "total": int, "has_more": bool}}

simprouat_get_job(job_id, company_id)
  {"id": int, "name": str, "type": str, "stage": str, "status": str, "customer": {"id", "name"}, "site": {"id", "name"},
   "date_issued": "YYYY-MM-DD", "due_date": str | null, "completed_date": str | null, "total": {...},
   "salesperson": {...}, "description": str, "order_no": str, "project_manager": {...} | null,
   "technicians": [{"id", "name"}], "notes": str | null, "date_modified": str}

simprouat_get_site(site_id, company_id)
  {"id": int, "name": str, "address": str, "address_parts": {...}, "zone": str, "public_notes": str | null,
   "archived": bool, "customers": [{"id", "name"}]}

simprouat_get_job_timeline(job_id, page, page_size, company_id)                newest first
  {"job_id": int, "events": [{"type": str, "message": str, "staff": {"id": int, "name": str}, "date": iso}],
   "page": {"page": int, "page_size": int, "total": null, "has_more": bool}}
```

Timeline entry types seen: `Schedule` ("Attend site from HH:MM to HH:MM."), `Mobile Status`, `Mobile Signature` ("Technician signature captured (HH:MM)"), `Work Order Description`, `Work Order Technician Notes`, `General Message`, `Customer Invoice`, `Customer Credit`, `Customer Note`, `Vendor Order`.

Mobile Status messages seen: "Mobile status set to Travelling (HH:MM)", "... Onsite (HH:MM)", "... Completed (HH:MM)", "... End Of Day (HH:MM)", "... Follow Up Required (HH:MM)", and two in one entry: "Mobile status set to Completed (HH:MM) Mobile status set to Onsite (HH:MM)".

Data: schedules run from at least September 2024 to January 2025 (1,366 in November 2024); 20 November 2024 has 119 job visits.
