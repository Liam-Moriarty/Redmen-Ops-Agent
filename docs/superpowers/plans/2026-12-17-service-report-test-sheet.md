# Service report test sheet: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans. Steps use checkbox syntax.

**Goal:** the Service report crew works only for who is on the list and drafts an email with the signed test sheet attached.
**Architecture:** a pure matcher (`watch/report_list.py`) over a list kept in the ledger; a photo reader
(`watch/test_sheet.py`) over one new read on the Simpro port; a second draft kind (`test_sheet`) in the existing crew.
**Tech Stack:** Python 3.12 in Docker, SQLite, pytest, the Hub kit.
**Spec:** `docs/superpowers/specs/2026-12-17-service-report-test-sheet-design.md`

## Global Constraints
- Run everything in the `tests` container. ruff and mypy (strict) stay clean. The kit check stays READY TO DEPLOY.
- Simpro and Redadair Forms are read only. No real client data. No record carries "test data", "sample" or "demo".
- Staff wording: plain, "staff" and never "people"; no developer words.

## Review Focus
1. A job name with no frequency ("Sprinkler system test"): counts, and the card says to check.
2. "6 monthly" must not be read as "monthly".
3. A photo named `.heic`, over 5 MB, or with content that is not a picture: draft still made, staff told.
4. Staff press "The visit is finished" while the sheet is still missing: no email, the card comes back.
5. "Needs changes" or "Draft is good" must not lose the attached sheet.

### Task 1: who asks for what
**Files:** `domain/report_request_models.py`, `watch/report_list.py`, `domain/simpro_models.py` (customer number),
`gateways/read_only.py`, `gateways/uat_translate.py`, `store/ledger.py`, `gateways/ports.py`, `fixture_report_list.py`,
`factory.py`, `deps.py`; tests `test_report_list.py`, `test_ledger.py`, `test_read_only.py`.
**Produces:** `frequencies_of(job) -> frozenset[str]`; `is_test(job, rules) -> bool`;
`wanted(schedule_id, job, entries, rules) -> Wanted(test_sheet, service_report, how_often_unclear)`;
`report_list(deps) -> list[ReportRequest]`; `Ledger.fill_report_list`, `report_list`, `add_report_request`,
`remove_report_request`; `Deps.reports: ReportListReader`.
- [ ] Failing tests, code, passing tests, commit.

### Task 2: the photo of the test sheet
**Files:** `watch/test_sheet.py`, `SimproReader.get_photo(work_order_id, attachment_id) -> bytes | None`, fixture pictures in
`fixtures/photos/`, `rules.v1.toml` `[test_sheet] photo_words`; tests `test_test_sheet.py`.
**Produces:** `find_test_sheet(visit, deps) -> TestSheet(found: bool, pictures: tuple[(name, bytes)], problems: tuple[str])`.
- [ ] Failing tests, code, passing tests, commit.

### Task 3: the email, the cards and the crew
**Files:** `drafting/test_sheet_email.py`, `notice_checklist.py`, `review_loop.py`, `job_ref.py`, `cards.py`,
`visit_check.py` (`sheet_found`), `crews/common.py` (`pictures`), `crews/service_report.py`; tests beside each.
**Produces:** `build_test_sheet_email(visit, frequencies) -> str`; `DraftKind.TEST_SHEET`; `draft_card(..., pictures=())`.
- [ ] Failing tests, code, passing tests, commit.

### Task 4: the list card and the chat
**Files:** `cards.report_list_card`, `crews/service_report.py` (`report_list`), `captain/tools.py`
(`show_report_list_card(visit_number)`, `who_gets_reports()`), `captain.v1.md`; tests `test_captain_tools.py`,
`test_tool_surface.py`, `test_service_report_crew.py`.
- [ ] Failing tests, code, passing tests, commit.

### Task 5: the made-up day, documents, checks
**Files:** fixtures, `tests/e2e`, `docs/architecture.md`, `security.md`, `runbook.md`, `test-results.md`, `CHANGELOG.md`,
`CLAUDE.md`.
- [ ] The whole suite, ruff, mypy, kit check, a run in the container; commit.
