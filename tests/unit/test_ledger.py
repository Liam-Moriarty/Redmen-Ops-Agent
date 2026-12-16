import sqlite3
import threading
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from redmen_ops.domain.forms_models import TestForm, TestItem
from redmen_ops.store.ledger import Draft, FieldNotes, Ledger


def make(tmp_path: Path) -> Ledger:
    return Ledger(tmp_path / "l.sqlite3")


def test_a_claim_succeeds_once(tmp_path):
    ledger = make(tmp_path)
    assert ledger.claim(48213, "on_the_way") is True
    assert ledger.claim(48213, "on_the_way") is False


def test_is_claimed_only_reads(tmp_path):
    ledger = make(tmp_path)
    assert ledger.is_claimed(48213, "service_report") is False
    assert ledger.is_claimed(48213, "service_report") is False  # asking claims nothing
    assert ledger.claim(48213, "service_report") is True
    assert ledger.is_claimed(48213, "service_report") is True
    assert ledger.is_claimed(48214, "service_report") is False
    ledger.release(48213, "service_report")
    assert ledger.is_claimed(48213, "service_report") is False


def test_claims_are_per_visit_and_per_kind(tmp_path):
    ledger = make(tmp_path)
    assert ledger.claim(48213, "visit_notice") is True
    assert ledger.claim(48214, "on_the_way") is True
    assert ledger.claim(48213, "on_the_way") is True


def test_two_connections_cannot_both_claim(tmp_path):
    path = tmp_path / "l.sqlite3"
    first, second = Ledger(path), Ledger(path)
    results: list[bool] = []
    barrier = threading.Barrier(2)

    def go(ledger: Ledger) -> None:
        barrier.wait()
        results.append(ledger.claim(1, "visit_notice"))

    threads = [threading.Thread(target=go, args=(x,)) for x in (first, second)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(results) == [False, True]


def test_two_connections_agree_on_the_first_day(tmp_path):
    path = tmp_path / "l.sqlite3"
    d = date(2026, 12, 10)
    assert Ledger(path).first_seen_day(5, d) == d
    assert Ledger(path).first_seen_day(5, d + timedelta(days=3)) == d


def test_a_released_claim_can_be_claimed_again(tmp_path):
    ledger = make(tmp_path)
    assert ledger.claim(1, "service_report") is True
    ledger.release(1, "service_report")
    assert ledger.claim(1, "service_report") is True
    ledger.release(9, "service_report")  # nothing to release: no error


def test_first_seen_day_keeps_the_first_day(tmp_path):
    ledger = make(tmp_path)
    d = date(2026, 12, 10)
    assert ledger.first_seen_day(48217, d) == d
    assert ledger.first_seen_day(48217, d + timedelta(days=14)) == d


def test_booked_seen_on_keeps_the_first_day(tmp_path):
    path = tmp_path / "l.sqlite3"
    d1, d2 = date(2026, 12, 9), date(2026, 12, 11)
    with Ledger(path) as ledger:
        assert ledger.booked_seen_on(1, d1) == d1
        assert ledger.booked_seen_on(1, d2) == d1
        assert ledger.booked_seen_on(2, d2) == d2
    with Ledger(path) as reopened:
        assert reopened.booked_seen_on(1, d2) == d1


def test_a_newer_draft_is_the_latest(tmp_path):
    ledger = make(tmp_path)
    first = ledger.save_draft(1, "visit_notice", "one", True, [])
    second = ledger.save_draft(1, "visit_notice", "two", False, ["too long", "no date"])
    latest = ledger.latest_draft(1, "visit_notice")
    assert isinstance(latest, Draft)
    assert latest.id == second > first
    assert latest.text == "two" and latest.passed is False
    assert latest.problems == ("too long", "no date")
    assert latest.status == "waiting"
    assert latest.created_at.tzinfo is not None
    assert ledger.get_draft(first) is not None and ledger.get_draft(first).text == "one"  # type: ignore[union-attr]
    assert ledger.get_draft(999) is None
    assert ledger.latest_draft(2, "visit_notice") is None


def test_field_notes_round_trip_with_a_form(tmp_path):
    ledger = make(tmp_path)
    form = TestForm(
        job_id=20417,
        visit_date=date(2026, 12, 10),
        technician_name="A Tech",
        standard="AS 1851",
        items=[TestItem(asset_name="Panel", location="Lobby", service_level="Monthly", result="Pass")],
    )
    when = datetime(2026, 12, 10, 4, 30, tzinfo=UTC)
    notes = FieldNotes("Tested all heads", True, ("a.jpg", "b.jpg"), True, False, form, when)
    assert ledger.get_field_notes(7) is None
    ledger.save_field_notes(7, notes)
    assert ledger.get_field_notes(7) == notes
    again = FieldNotes("Second", False, (), False, False, None, when)
    ledger.save_field_notes(7, again)
    assert ledger.get_field_notes(7) == again


def test_waiting_drafts_leave_out_decided_ones(tmp_path):
    ledger = make(tmp_path)
    a = ledger.save_draft(1, "visit_notice", "a", True, [])
    b = ledger.save_draft(2, "visit_notice", "b", True, [])
    c = ledger.save_draft(3, "service_report", "c", True, [])
    ledger.set_draft_status(b, "good", "Sam")
    assert [d.id for d in ledger.waiting_drafts()] == [c, a]
    assert [d.id for d in ledger.waiting_drafts(limit=1)] == [c]


def test_waiting_drafts_use_only_the_latest_draft_of_each_kind(tmp_path):
    ledger = make(tmp_path)
    old = ledger.save_draft(1, "visit_notice", "old", True, [])
    new = ledger.save_draft(1, "visit_notice", "new", True, [])
    assert [d.id for d in ledger.waiting_drafts()] == [new]
    ledger.set_draft_status(new, "not_needed", "Sam")
    assert ledger.waiting_drafts() == []
    assert ledger.get_draft(old).status == "waiting"  # type: ignore[union-attr]


def test_text_with_quotes_and_sql_is_stored_as_text(tmp_path):
    ledger = make(tmp_path)
    nasty = "'); DROP TABLE drafts;--"
    i = ledger.save_draft(1, "visit_notice", nasty, True, [nasty])
    d = ledger.get_draft(i)
    assert d is not None and d.text == nasty and d.problems == (nasty,)
    assert ledger.latest_draft(1, "visit_notice") is not None


def test_visit_decisions(tmp_path):
    ledger = make(tmp_path)
    assert ledger.get_visit_decision(1) is None
    ledger.set_visit_decision(1, "return_visit", "Sam")
    assert ledger.get_visit_decision(1) == "return_visit"
    ledger.set_visit_decision(1, "finished", "Sam")
    assert ledger.get_visit_decision(1) == "finished"


@pytest.mark.parametrize("kind", ["", "ab", "Visit", "visit-notice", "x" * 25, "a'; --"])
def test_bad_kinds_are_refused(tmp_path, kind):
    ledger = make(tmp_path)
    with pytest.raises(ValueError):
        ledger.claim(1, kind)
    with pytest.raises(ValueError):
        ledger.release(1, kind)
    with pytest.raises(ValueError):
        ledger.save_draft(1, kind, "t", True, [])
    with pytest.raises(ValueError):
        ledger.latest_draft(1, kind)


def test_bad_status_decision_by_and_limit_are_refused(tmp_path):
    ledger = make(tmp_path)
    i = ledger.save_draft(1, "visit_notice", "t", True, [])
    with pytest.raises(ValueError):
        ledger.set_draft_status(i, "sent", "Sam")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        ledger.set_draft_status(i, "good", "x" * 81)
    with pytest.raises(ValueError):
        ledger.set_visit_decision(1, "done", "Sam")  # type: ignore[arg-type]
    for limit in (0, 101, -1):
        with pytest.raises(ValueError):
            ledger.waiting_drafts(limit)
    assert ledger.get_draft(i).status == "waiting"  # type: ignore[union-attr]


def test_the_parent_folder_is_created_and_the_schema_is_versioned(tmp_path):
    path = tmp_path / "deep" / "er" / "l.sqlite3"
    with Ledger(path) as ledger:
        ledger.claim(1, "visit_notice")
    raw = sqlite3.connect(path)
    assert raw.execute("SELECT version FROM schema_version").fetchone() == (4,)
    assert raw.execute("PRAGMA journal_mode").fetchone() == ("wal",)
    raw.close()
    Ledger(path).close()  # opening an existing file again is fine


def test_claimed_at_is_aware_utc(tmp_path):
    ledger = make(tmp_path)
    ledger.claim(1, "visit_notice")
    row = ledger._conn.execute("SELECT claimed_at FROM claims").fetchone()
    assert datetime.fromisoformat(row[0]).utcoffset() == timedelta(0)


def test_earlier_finds_counts_the_reads_of_each_look(tmp_path: Path) -> None:
    ledger = Ledger(tmp_path / "finds.sqlite3")
    assert [ledger.earlier_finds("job-board") for _ in range(3)] == [0, 1, 2]
    assert ledger.earlier_finds("client-notice") == 0
    again = Ledger(tmp_path / "finds.sqlite3")  # kept across restarts
    assert again.earlier_finds("job-board") == 3
    with pytest.raises(ValueError, match="crew key"):
        ledger.earlier_finds("x; DROP TABLE claims")


def test_a_v1_ledger_file_migrates_and_keeps_its_rows(tmp_path):
    path = tmp_path / "old.sqlite3"
    raw = sqlite3.connect(path)
    raw.executescript(
        """
        CREATE TABLE schema_version (version INTEGER NOT NULL);
        INSERT INTO schema_version VALUES (1);
        CREATE TABLE claims (schedule_id INTEGER NOT NULL, kind TEXT NOT NULL, claimed_at TEXT NOT NULL,
            PRIMARY KEY (schedule_id, kind));
        INSERT INTO claims VALUES (7, 'visit_notice', '2026-12-01T00:00:00+00:00');
        CREATE TABLE drafts (id INTEGER PRIMARY KEY AUTOINCREMENT, schedule_id INTEGER NOT NULL,
            kind TEXT NOT NULL, text TEXT NOT NULL, passed INTEGER NOT NULL, problems TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'waiting', decided_by TEXT, created_at TEXT NOT NULL);
        INSERT INTO drafts (schedule_id, kind, text, passed, problems, created_at)
            VALUES (7, 'visit_notice', 'old text', 1, '[]', '2026-12-01T00:00:00+00:00');
        """
    )
    raw.close()
    with Ledger(path) as ledger:
        assert ledger.is_claimed(7, "visit_notice")
        draft = ledger.latest_draft(7, "visit_notice")
        assert draft is not None and draft.text == "old text" and draft.round == 1
        assert ledger.current_round(7) == 1
        assert ledger.start_round(7, "new_date") == 2
    raw = sqlite3.connect(path)
    assert raw.execute("SELECT version FROM schema_version").fetchall() == [(4,)]
    raw.close()
    Ledger(path).close()  # a migrated file opens again


def test_rounds_count_up_per_visit(tmp_path):
    ledger = make(tmp_path)
    assert ledger.current_round(1) == 1
    assert ledger.start_round(1, "more_notice") == 2
    assert ledger.start_round(1, "new_date") == 3
    assert ledger.current_round(1) == 3
    assert ledger.current_round(2) == 1
    assert ledger.start_round(2, "new_date") == 2
    with pytest.raises(ValueError):
        ledger.start_round(1, "other")
    assert ledger.current_round(1) == 3


def test_a_reply_is_kept_per_round(tmp_path):
    ledger = make(tmp_path)
    assert ledger.latest_reply(1, 1) is None
    first = ledger.save_reply(1, 1, "Yes, fine.")
    assert isinstance(first, int)
    ledger.save_reply(1, 2, "Please make it the 20th.")
    assert ledger.latest_reply(1, 1) == "Yes, fine."
    assert ledger.latest_reply(1, 2) == "Please make it the 20th."
    ledger.save_reply(1, 2, "Actually the 21st.")
    assert ledger.latest_reply(1, 2) == "Actually the 21st."
    assert ledger.latest_reply(2, 1) is None


def test_a_reply_round_is_answered_once(tmp_path):
    ledger = make(tmp_path)
    assert ledger.answer_reply(1, 1) is True
    assert ledger.answer_reply(1, 1) is False
    assert ledger.answer_reply(1, 2) is True
    assert ledger.answer_reply(2, 1) is True


def test_approval_state(tmp_path):
    ledger = make(tmp_path)
    assert ledger.get_approval(1) is None
    ledger.set_approval(1, "waiting", "Redmen Ops")
    assert ledger.get_approval(1) == "waiting"
    ledger.set_approval(1, "approved", "Sam")
    assert ledger.get_approval(1) == "approved"
    assert ledger.get_approval(2) is None
    with pytest.raises(ValueError):
        ledger.set_approval(1, "maybe", "Sam")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        ledger.set_approval(1, "declined", "")


def test_drafts_carry_a_round(tmp_path):
    ledger = make(tmp_path)
    ledger.save_draft(1, "visit_notice", "round one", True, [])
    ledger.save_draft(1, "visit_notice", "round two", True, [], round_=2)
    latest = ledger.latest_draft(1, "visit_notice")
    assert latest is not None and latest.text == "round two" and latest.round == 2
    one = ledger.latest_draft(1, "visit_notice", round_=1)
    assert one is not None and one.text == "round one" and one.round == 1
    assert ledger.latest_draft(1, "visit_notice", round_=3) is None


def test_pending_new_date(tmp_path):
    ledger = make(tmp_path)
    assert ledger.pending_new_date(1) is False
    ledger.start_round(1, "more_notice")
    assert ledger.pending_new_date(1) is False
    ledger.start_round(1, "new_date")
    assert ledger.pending_new_date(1) is True
    ledger.save_draft(1, "visit_notice", "new notice", True, [], round_=3)
    assert ledger.pending_new_date(1) is False


def test_a_round_is_never_a_digit_in_a_kind(tmp_path):
    ledger = make(tmp_path)
    with pytest.raises(ValueError):
        ledger.claim(1, "visit_notice_2")
    with pytest.raises(ValueError):
        ledger.latest_draft(1, "visit_notice_2")


def test_a_reply_keeps_the_checked_reason_of_its_reading(tmp_path):
    ledger = make(tmp_path)
    assert ledger.latest_reason(1, 1) is None
    ledger.save_reply(1, 1, "No thanks, we have changed provider.", reason="we have changed provider")
    assert ledger.latest_reason(1, 1) == "we have changed provider"
    ledger.save_reply(1, 1, "Sorry, a second email.")  # the newest reply of the round counts
    assert ledger.latest_reason(1, 1) is None
    assert ledger.latest_reason(1, 2) is None


def test_reply_answered_only_reads(tmp_path):
    ledger = make(tmp_path)
    assert ledger.reply_answered(1, 1) is False
    assert ledger.reply_answered(1, 1) is False  # asking uses nothing up
    assert ledger.answer_reply(1, 1) is True
    assert ledger.reply_answered(1, 1) is True and ledger.reply_answered(1, 2) is False


def test_a_v2_ledger_file_gains_the_reason_column_and_keeps_its_replies(tmp_path):
    path = tmp_path / "v2.sqlite3"
    raw = sqlite3.connect(path)
    raw.executescript(
        """
        CREATE TABLE schema_version (version INTEGER NOT NULL);
        INSERT INTO schema_version VALUES (2);
        CREATE TABLE replies (id INTEGER PRIMARY KEY AUTOINCREMENT, schedule_id INTEGER NOT NULL,
            round INTEGER NOT NULL, text TEXT NOT NULL, saved_at TEXT NOT NULL);
        INSERT INTO replies (schedule_id, round, text, saved_at)
            VALUES (7, 1, 'Yes, fine.', '2026-12-01T00:00:00+00:00');
        """
    )
    raw.close()
    with Ledger(path) as ledger:
        assert ledger.latest_reply(7, 1) == "Yes, fine." and ledger.latest_reason(7, 1) is None
        ledger.save_reply(7, 1, "No.", reason="No")
        assert ledger.latest_reason(7, 1) == "No"
    raw = sqlite3.connect(path)
    assert raw.execute("SELECT version FROM schema_version").fetchall() == [(4,)]
    raw.close()
    Ledger(path).close()  # a migrated file opens again


# ---- final fix pass: the day each notice named, one waiting card per round, one write for a new round ----


def test_a_v3_ledger_file_gains_the_notice_day_and_keeps_its_drafts(tmp_path):
    path = tmp_path / "v3.sqlite3"
    raw = sqlite3.connect(path)
    raw.executescript(
        """
        CREATE TABLE schema_version (version INTEGER NOT NULL);
        INSERT INTO schema_version VALUES (3);
        CREATE TABLE drafts (id INTEGER PRIMARY KEY AUTOINCREMENT, schedule_id INTEGER NOT NULL,
            kind TEXT NOT NULL, text TEXT NOT NULL, passed INTEGER NOT NULL, problems TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'waiting', decided_by TEXT, created_at TEXT NOT NULL,
            round INTEGER NOT NULL DEFAULT 1);
        INSERT INTO drafts (schedule_id, kind, text, passed, problems, status, created_at)
            VALUES (7, 'visit_notice', 'old text', 1, '[]', 'good', '2026-12-01T00:00:00+00:00');
        """
    )
    raw.close()
    with Ledger(path) as ledger:
        draft = ledger.latest_draft(7, "visit_notice")
        assert draft is not None and draft.text == "old text" and draft.day is None
        assert ledger.latest_notice_day(7) is None  # an old row names no day: the caller falls back
        assert ledger.claim_waiting_card(7, 1) is True
    raw = sqlite3.connect(path)
    assert raw.execute("SELECT version FROM schema_version").fetchall() == [(4,)]
    raw.close()
    Ledger(path).close()  # a migrated file opens again


def test_the_latest_notice_day_is_the_day_of_the_newest_notice_marked_sent(tmp_path):
    ledger = make(tmp_path)
    assert ledger.latest_notice_day(1) is None
    first = ledger.save_draft(1, "visit_notice", "a", True, [], 1, day=date(2027, 1, 4))
    ledger.set_draft_status(first, "good", "Jane Doe")
    ledger.start_round(1, "new_date")
    second = ledger.save_draft(1, "visit_notice", "b", True, [], 2, day=date(2027, 1, 6))
    assert ledger.latest_notice_day(1) == date(2027, 1, 4)  # the round-2 notice is not sent yet
    ledger.set_draft_status(second, "good", "Jane Doe")
    assert ledger.latest_notice_day(1) == date(2027, 1, 6)
    ledger.save_draft(1, "visit_moved", "c", True, [], 2, day=date(2027, 1, 11))
    assert ledger.latest_notice_day(1) == date(2027, 1, 6)  # only visit notices count
    got = ledger.get_draft(second)
    assert got is not None and got.day == date(2027, 1, 6)


def test_a_waiting_card_is_claimed_once_per_round(tmp_path):
    ledger = make(tmp_path)
    assert ledger.claim_waiting_card(1, 1) is True
    assert ledger.claim_waiting_card(1, 1) is False
    assert ledger.claim_waiting_card(1, 2) is True and ledger.claim_waiting_card(2, 1) is True
    ledger.release_waiting_card(1, 1)
    assert ledger.claim_waiting_card(1, 1) is True


def test_a_full_waiting_card_may_follow_a_phone_only_one_once(tmp_path):
    ledger = make(tmp_path)
    assert ledger.claim_waiting_card(1, 1, phone_only=True) is True
    assert ledger.claim_waiting_card(1, 1, phone_only=True) is False
    assert ledger.claim_waiting_card(1, 1) is True  # a notice went out after all: every button
    assert ledger.claim_waiting_card(1, 1) is False
    assert ledger.claim_waiting_card(1, 1, phone_only=True) is False  # never back to phone only


def test_a_new_round_and_its_notice_are_saved_together(tmp_path):
    ledger = make(tmp_path)
    number, draft_id = ledger.start_round_with_draft(
        1, "more_notice", "visit_notice", "again", True, [], day=date(2027, 1, 11)
    )
    assert number == 2 and ledger.current_round(1) == 2
    draft = ledger.get_draft(draft_id)
    assert draft is not None and draft.round == 2 and draft.day == date(2027, 1, 11)


def test_a_failed_draft_save_leaves_no_half_started_round(tmp_path):
    ledger = make(tmp_path)
    ledger._conn.execute(
        "CREATE TRIGGER no_drafts BEFORE INSERT ON drafts BEGIN SELECT RAISE(ABORT, 'disk full'); END"
    )
    with pytest.raises(sqlite3.DatabaseError):
        ledger.start_round_with_draft(1, "more_notice", "visit_notice", "again", True, [])
    assert ledger.current_round(1) == 1
    assert ledger.latest_draft(1, "visit_notice") is None
    ledger._conn.execute("DROP TRIGGER no_drafts")
    assert ledger.start_round_with_draft(1, "more_notice", "visit_notice", "again", True, [])[0] == 2
