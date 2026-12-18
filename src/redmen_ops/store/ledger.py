"""The service's own record of what it has already done for each visit.

SQLite, standard library only. It is how the same email is never drafted twice: a claim is made once per
(visit, kind). The ledger stores text exactly as given; the caller redacts before saving. It never logs text.
"""

from __future__ import annotations

import json
import re
import sqlite3
import threading
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from types import TracebackType
from typing import Any, Literal

from redmen_ops.domain.forms_models import TestForm
from redmen_ops.domain.report_request_models import ReportRequest

SCHEMA_VERSION = 5
_KIND = re.compile(r"^[a-z_]{3,24}$")
_STATUSES = ("waiting", "good", "not_needed")
_DECISIONS = ("finished", "return_visit")
_APPROVALS = ("waiting", "approved", "declined")
_ROUND_REASONS = ("more_notice", "new_date")

Approval = Literal["waiting", "approved", "declined"]
_MAX_BY = 80

_SCHEMA = """
CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS claims (
    schedule_id INTEGER NOT NULL,
    kind TEXT NOT NULL,
    claimed_at TEXT NOT NULL,
    PRIMARY KEY (schedule_id, kind)
);
CREATE TABLE IF NOT EXISTS first_seen (
    schedule_id INTEGER PRIMARY KEY,
    day TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS booked_seen (
    schedule_id INTEGER PRIMARY KEY,
    day TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS drafts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    schedule_id INTEGER NOT NULL,
    kind TEXT NOT NULL,
    text TEXT NOT NULL,
    passed INTEGER NOT NULL,
    problems TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'waiting',
    decided_by TEXT,
    created_at TEXT NOT NULL,
    round INTEGER NOT NULL DEFAULT 1,
    day TEXT
);
CREATE INDEX IF NOT EXISTS drafts_by_visit ON drafts (schedule_id, kind, id);
CREATE TABLE IF NOT EXISTS waiting_cards (
    schedule_id INTEGER NOT NULL,
    round INTEGER NOT NULL,
    posted_at TEXT NOT NULL,
    phone_only INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (schedule_id, round)
);
CREATE TABLE IF NOT EXISTS notice_rounds (
    schedule_id INTEGER NOT NULL,
    round INTEGER NOT NULL,
    reason TEXT NOT NULL,
    started_at TEXT NOT NULL,
    PRIMARY KEY (schedule_id, round)
);
CREATE TABLE IF NOT EXISTS replies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    schedule_id INTEGER NOT NULL,
    round INTEGER NOT NULL,
    text TEXT NOT NULL,
    saved_at TEXT NOT NULL,
    reason TEXT
);
CREATE INDEX IF NOT EXISTS replies_by_visit ON replies (schedule_id, round, id);
CREATE TABLE IF NOT EXISTS reply_answers (
    schedule_id INTEGER NOT NULL,
    round INTEGER NOT NULL,
    answered_at TEXT NOT NULL,
    PRIMARY KEY (schedule_id, round)
);
CREATE TABLE IF NOT EXISTS approvals (
    schedule_id INTEGER PRIMARY KEY,
    state TEXT NOT NULL,
    decided_by TEXT NOT NULL,
    decided_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS field_notes (
    schedule_id INTEGER PRIMARY KEY,
    work_note TEXT NOT NULL,
    customer_visible INTEGER NOT NULL,
    photo_names TEXT NOT NULL,
    technician_signed INTEGER NOT NULL,
    customer_signed INTEGER NOT NULL,
    form TEXT,
    collected_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS find_calls (
    look TEXT PRIMARY KEY,
    calls INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS visit_decisions (
    schedule_id INTEGER PRIMARY KEY,
    decision TEXT NOT NULL,
    decided_by TEXT NOT NULL,
    decided_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS report_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    level TEXT NOT NULL,
    customer_id INTEGER NOT NULL,
    site_id INTEGER,
    visit_id INTEGER,
    client_group TEXT NOT NULL DEFAULT '',
    document TEXT NOT NULL,
    how_often TEXT NOT NULL,
    added_on TEXT NOT NULL,
    added_by TEXT NOT NULL,
    removed_at TEXT,
    removed_by TEXT
);
CREATE TABLE IF NOT EXISTS report_list_filled (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    filled_at TEXT NOT NULL
);
"""


@dataclass(frozen=True)
class Draft:
    id: int
    schedule_id: int
    kind: str
    text: str
    passed: bool
    problems: tuple[str, ...]
    status: str
    created_at: datetime
    round: int = 1
    day: date | None = None  # the visit day a visit notice named; None for other kinds and old rows


@dataclass(frozen=True)
class FieldNotes:
    work_note: str
    customer_visible: bool
    photo_names: tuple[str, ...]
    technician_signed: bool
    customer_signed: bool
    form: TestForm | None
    collected_at: datetime


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _aware(text: str) -> datetime:
    value = datetime.fromisoformat(text)
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def _iso(day: date | None) -> str | None:
    return day.isoformat() if day is not None else None


def _check_kind(kind: str) -> None:
    if not isinstance(kind, str) or not _KIND.fullmatch(kind):
        raise ValueError("kind must be 3 to 24 lower-case letters or underscores")


def _check_by(by: str) -> None:
    if not isinstance(by, str) or not 1 <= len(by) <= _MAX_BY:
        raise ValueError(f"by must be 1 to {_MAX_BY} characters")


def _draft(row: tuple[Any, ...]) -> Draft:
    return Draft(
        id=row[0],
        schedule_id=row[1],
        kind=row[2],
        text=row[3],
        passed=bool(row[4]),
        problems=tuple(json.loads(row[5])),
        status=row[6],
        created_at=_aware(row[7]),
        round=int(row[8]),
        day=date.fromisoformat(row[9]) if row[9] else None,
    )


_INSERT_DRAFT = (
    "INSERT INTO drafts (schedule_id, kind, text, passed, problems, status, created_at, round, day)"
    " VALUES (?, ?, ?, ?, ?, 'waiting', ?, ?, ?)"
)

_INSERT_REQUEST = (
    "INSERT INTO report_requests (level, customer_id, site_id, visit_id, client_group, document, how_often,"
    " added_on, added_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)"
)


def _request_row(entry: ReportRequest, by: str) -> tuple[Any, ...]:
    return (
        entry.level,
        entry.customer_id,
        entry.site_id,
        entry.visit_id,
        entry.group,
        entry.document,
        entry.when,
        entry.added_on.isoformat(),
        by,
    )


class Ledger:
    def __init__(self, path: Path) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None, timeout=5)
        self._conn.execute("PRAGMA busy_timeout=5000")
        self._conn.execute("PRAGMA journal_mode=WAL")
        with self._lock:
            self._conn.executescript(_SCHEMA)
            # A version 1 file has no round column on drafts; add it, keeping every row (round 1).
            columns = [row[1] for row in self._conn.execute("PRAGMA table_info(drafts)")]
            if "round" not in columns:
                self._conn.execute("ALTER TABLE drafts ADD COLUMN round INTEGER NOT NULL DEFAULT 1")
            # A version 2 file keeps no checked reason with a reply; add it, empty for the old rows.
            columns = [row[1] for row in self._conn.execute("PRAGMA table_info(replies)")]
            if "reason" not in columns:
                self._conn.execute("ALTER TABLE replies ADD COLUMN reason TEXT")
            # A version 3 file keeps no day with a draft; add it, empty for the old rows.
            columns = [row[1] for row in self._conn.execute("PRAGMA table_info(drafts)")]
            if "day" not in columns:
                self._conn.execute("ALTER TABLE drafts ADD COLUMN day TEXT")
            self._conn.execute(
                "INSERT INTO schema_version (version)"
                " SELECT ? WHERE NOT EXISTS (SELECT 1 FROM schema_version)",
                (SCHEMA_VERSION,),
            )
            self._conn.execute(
                "UPDATE schema_version SET version = ? WHERE version < ?", (SCHEMA_VERSION,) * 2
            )

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def __enter__(self) -> Ledger:
        return self

    def __exit__(
        self, exc_type: type[BaseException] | None, exc: BaseException | None, tb: TracebackType | None
    ) -> None:
        self.close()

    def _run(self, sql: str, params: tuple[Any, ...] = ()) -> tuple[int, int | None]:
        """Run one write; return (rows changed, last row id)."""
        with self._lock:
            cursor = self._conn.execute(sql, params)
            return cursor.rowcount, cursor.lastrowid

    def _one(self, sql: str, params: tuple[Any, ...] = ()) -> tuple[Any, ...] | None:
        with self._lock:
            row: tuple[Any, ...] | None = self._conn.execute(sql, params).fetchone()
            return row

    def _all(self, sql: str, params: tuple[Any, ...] = ()) -> list[tuple[Any, ...]]:
        with self._lock:
            rows: list[tuple[Any, ...]] = self._conn.execute(sql, params).fetchall()
            return rows

    # claims ---------------------------------------------------------------------------------------------

    def claim(self, schedule_id: int, kind: str) -> bool:
        _check_kind(kind)
        changed, _ = self._run(
            "INSERT OR IGNORE INTO claims (schedule_id, kind, claimed_at) VALUES (?, ?, ?)",
            (schedule_id, kind, _now()),
        )
        return changed == 1

    def is_claimed(self, schedule_id: int, kind: str) -> bool:
        """Whether the claim is held. Reads only: it never takes a claim."""
        _check_kind(kind)
        row = self._one(
            "SELECT 1 FROM claims WHERE schedule_id = ? AND kind = ?",
            (schedule_id, kind),
        )
        return row is not None

    def release(self, schedule_id: int, kind: str) -> None:
        _check_kind(kind)
        self._run("DELETE FROM claims WHERE schedule_id = ? AND kind = ?", (schedule_id, kind))

    def earlier_finds(self, look: str) -> int:
        """How many times this look was read before now; this read is then counted."""
        if not isinstance(look, str) or not re.fullmatch(r"[a-z0-9-]{3,40}", look):
            raise ValueError("look must be a crew key")
        with self._lock:
            row = self._conn.execute("SELECT calls FROM find_calls WHERE look = ?", (look,)).fetchone()
            self._conn.execute(
                "INSERT INTO find_calls (look, calls) VALUES (?, 1)"
                " ON CONFLICT (look) DO UPDATE SET calls = calls + 1",
                (look,),
            )
        return int(row[0]) if row is not None else 0

    def first_seen_day(self, schedule_id: int, day: date) -> date:
        self._run(
            "INSERT OR IGNORE INTO first_seen (schedule_id, day) VALUES (?, ?)",
            (schedule_id, day.isoformat()),
        )
        row = self._one("SELECT day FROM first_seen WHERE schedule_id = ?", (schedule_id,))
        if row is None:
            raise RuntimeError("first seen day was not stored")
        return date.fromisoformat(row[0])

    def booked_seen_on(self, schedule_id: int, today: date) -> date:
        """The first day Redmen Ops saw this visit booked: stored on the first call, the same after."""
        self._run(
            "INSERT OR IGNORE INTO booked_seen (schedule_id, day) VALUES (?, ?)",
            (schedule_id, today.isoformat()),
        )
        row = self._one("SELECT day FROM booked_seen WHERE schedule_id = ?", (schedule_id,))
        if row is None:
            raise RuntimeError("the booked day was not stored")
        return date.fromisoformat(row[0])

    # drafts ---------------------------------------------------------------------------------------------

    def save_draft(
        self,
        schedule_id: int,
        kind: str,
        text: str,
        passed: bool,
        problems: list[str],
        round_: int = 1,
        *,
        day: date | None = None,
    ) -> int:
        """`day` is the visit day a visit notice names, so a later "visit moved" email starts from it."""
        _check_kind(kind)
        _, row_id = self._run(
            _INSERT_DRAFT,
            (schedule_id, kind, text, int(passed), json.dumps(list(problems)), _now(), round_, _iso(day)),
        )
        if row_id is None:
            raise RuntimeError("draft was not stored")
        return row_id

    def latest_notice_day(self, schedule_id: int) -> date | None:
        """The day named by the newest visit notice staff marked as sent, or None (none, or an old row)."""
        row = self._one(
            "SELECT day FROM drafts WHERE schedule_id = ? AND kind = 'visit_notice' AND status = 'good'"
            " ORDER BY id DESC LIMIT 1",
            (schedule_id,),
        )
        return date.fromisoformat(row[0]) if row and row[0] else None

    def latest_draft(self, schedule_id: int, kind: str, round_: int | None = None) -> Draft | None:
        """The newest draft of this kind; of one round when given, else of any round."""
        _check_kind(kind)
        if round_ is None:
            row = self._one(
                "SELECT id, schedule_id, kind, text, passed, problems, status, created_at, round, day"
                " FROM drafts WHERE schedule_id = ? AND kind = ?"
                " ORDER BY id DESC LIMIT 1",
                (schedule_id, kind),
            )
        else:
            row = self._one(
                "SELECT id, schedule_id, kind, text, passed, problems, status, created_at, round, day"
                " FROM drafts WHERE schedule_id = ? AND kind = ? AND round = ?"
                " ORDER BY id DESC LIMIT 1",
                (schedule_id, kind, round_),
            )
        return _draft(row) if row else None

    def get_draft(self, draft_id: int) -> Draft | None:
        row = self._one(
            "SELECT id, schedule_id, kind, text, passed, problems, status, created_at, round, day"
            " FROM drafts WHERE id = ?",
            (draft_id,),
        )
        return _draft(row) if row else None

    def set_draft_status(
        self, draft_id: int, status: Literal["waiting", "good", "not_needed"], by: str
    ) -> None:
        if status not in _STATUSES:
            raise ValueError("unknown draft status")
        _check_by(by)
        self._run("UPDATE drafts SET status = ?, decided_by = ? WHERE id = ?", (status, by, draft_id))

    def waiting_drafts(self, limit: int = 20) -> list[Draft]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
            raise ValueError("limit must be 1 to 100")
        rows = self._all(
            "SELECT id, schedule_id, kind, text, passed, problems, status, created_at, round, day "
            "FROM drafts d WHERE d.status = 'waiting' AND d.id = "
            "(SELECT MAX(id) FROM drafts WHERE schedule_id = d.schedule_id AND kind = d.kind) "
            "ORDER BY d.id DESC LIMIT ?",
            (limit,),
        )
        return [_draft(row) for row in rows]

    # field notes ----------------------------------------------------------------------------------------

    def save_field_notes(self, schedule_id: int, notes: FieldNotes) -> None:
        form = notes.form.model_dump_json(by_alias=True) if notes.form is not None else None
        self._run(
            "INSERT OR REPLACE INTO field_notes (schedule_id, work_note, customer_visible, photo_names,"
            " technician_signed, customer_signed, form, collected_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                schedule_id,
                notes.work_note,
                int(notes.customer_visible),
                json.dumps(list(notes.photo_names)),
                int(notes.technician_signed),
                int(notes.customer_signed),
                form,
                notes.collected_at.astimezone(UTC).isoformat(),
            ),
        )

    def get_field_notes(self, schedule_id: int) -> FieldNotes | None:
        row = self._one(
            "SELECT work_note, customer_visible, photo_names, technician_signed, customer_signed, form,"
            " collected_at FROM field_notes WHERE schedule_id = ?",
            (schedule_id,),
        )
        if row is None:
            return None
        return FieldNotes(
            work_note=row[0],
            customer_visible=bool(row[1]),
            photo_names=tuple(json.loads(row[2])),
            technician_signed=bool(row[3]),
            customer_signed=bool(row[4]),
            form=TestForm.model_validate_json(row[5]) if row[5] is not None else None,
            collected_at=_aware(row[6]),
        )

    # visit decisions ------------------------------------------------------------------------------------

    def set_visit_decision(
        self, schedule_id: int, decision: Literal["finished", "return_visit"], by: str
    ) -> None:
        if decision not in _DECISIONS:
            raise ValueError("unknown visit decision")
        _check_by(by)
        self._run(
            "INSERT OR REPLACE INTO visit_decisions (schedule_id, decision, decided_by, decided_at)"
            " VALUES (?, ?, ?, ?)",
            (schedule_id, decision, by, _now()),
        )

    def get_visit_decision(self, schedule_id: int) -> str | None:
        row = self._one("SELECT decision FROM visit_decisions WHERE schedule_id = ?", (schedule_id,))
        return str(row[0]) if row else None

    # notice rounds, pasted replies and the client's approval ----------------------------------------------

    def current_round(self, schedule_id: int) -> int:
        row = self._one("SELECT MAX(round) FROM notice_rounds WHERE schedule_id = ?", (schedule_id,))
        return int(row[0]) if row and row[0] is not None else 1

    def start_round(self, schedule_id: int, reason: str) -> int:
        """Begin a new notice round for the visit; returns its number (2 for the first call)."""
        if reason not in _ROUND_REASONS:
            raise ValueError("reason must be more_notice or new_date")
        with self._lock:
            row = self._conn.execute(
                "SELECT COALESCE(MAX(round), 1) + 1 FROM notice_rounds WHERE schedule_id = ?", (schedule_id,)
            ).fetchone()
            number = int(row[0])
            self._conn.execute(
                "INSERT INTO notice_rounds (schedule_id, round, reason, started_at) VALUES (?, ?, ?, ?)",
                (schedule_id, number, reason, _now()),
            )
        return number

    def start_round_with_draft(
        self,
        schedule_id: int,
        reason: str,
        kind: str,
        text: str,
        passed: bool,
        problems: list[str],
        *,
        day: date | None = None,
    ) -> tuple[int, int]:
        """Begin a new round and save its first draft in one transaction: (round, draft id). A failure
        saves neither, so no round is left half started."""
        if reason not in _ROUND_REASONS:
            raise ValueError("reason must be more_notice or new_date")
        _check_kind(kind)
        problems_json = json.dumps(list(problems))
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                row = self._conn.execute(
                    "SELECT COALESCE(MAX(round), 1) + 1 FROM notice_rounds WHERE schedule_id = ?",
                    (schedule_id,),
                ).fetchone()
                number = int(row[0])
                self._conn.execute(
                    "INSERT INTO notice_rounds (schedule_id, round, reason, started_at) VALUES (?, ?, ?, ?)",
                    (schedule_id, number, reason, _now()),
                )
                cursor = self._conn.execute(
                    _INSERT_DRAFT,
                    (schedule_id, kind, text, int(passed), problems_json, _now(), number, _iso(day)),
                )
                draft_id = cursor.lastrowid
                if draft_id is None:
                    raise RuntimeError("draft was not stored")
                self._conn.execute("COMMIT")
            except BaseException:
                self._conn.execute("ROLLBACK")
                raise
        return number, draft_id

    def claim_waiting_card(self, schedule_id: int, round_: int, *, phone_only: bool = False) -> bool:
        """True the first time a round's "Waiting for the client" card is posted, False after; also True
        once when a card with every button follows a phone-only card (a notice went out after all)."""
        with self._lock:
            cursor = self._conn.execute(
                "INSERT OR IGNORE INTO waiting_cards (schedule_id, round, posted_at, phone_only)"
                " VALUES (?, ?, ?, ?)",
                (schedule_id, round_, _now(), int(phone_only)),
            )
            if cursor.rowcount == 1:
                return True
            if phone_only:
                return False
            cursor = self._conn.execute(
                "UPDATE waiting_cards SET phone_only = 0, posted_at = ?"
                " WHERE schedule_id = ? AND round = ? AND phone_only = 1",
                (_now(), schedule_id, round_),
            )
            return cursor.rowcount == 1

    def release_waiting_card(self, schedule_id: int, round_: int) -> None:
        """Give a round's waiting card back when posting it failed."""
        self._run("DELETE FROM waiting_cards WHERE schedule_id = ? AND round = ?", (schedule_id, round_))

    def asked_for_new_date(self, schedule_id: int) -> bool:
        """The client asked for another date at some point, so a proposal for it was posted."""
        row = self._one(
            "SELECT 1 FROM notice_rounds WHERE schedule_id = ? AND reason = 'new_date'", (schedule_id,)
        )
        return row is not None

    def pending_new_date(self, schedule_id: int) -> bool:
        """The current round was started for a new date and its notice is not drafted yet."""
        row = self._one(
            "SELECT round, reason FROM notice_rounds WHERE schedule_id = ? ORDER BY round DESC LIMIT 1",
            (schedule_id,),
        )
        if row is None or row[1] != "new_date":
            return False
        return self.latest_draft(schedule_id, "visit_notice", round_=int(row[0])) is None

    def save_reply(self, schedule_id: int, round_: int, text: str, reason: str | None = None) -> int:
        """`reason` is the reading's checked quote of the client's reason, if it found one."""
        _, row_id = self._run(
            "INSERT INTO replies (schedule_id, round, text, saved_at, reason) VALUES (?, ?, ?, ?, ?)",
            (schedule_id, round_, text, _now(), reason),
        )
        if row_id is None:
            raise RuntimeError("reply was not stored")
        return row_id

    def latest_reply(self, schedule_id: int, round_: int) -> str | None:
        row = self._one(
            "SELECT text FROM replies WHERE schedule_id = ? AND round = ? ORDER BY id DESC LIMIT 1",
            (schedule_id, round_),
        )
        return str(row[0]) if row else None

    def latest_reason(self, schedule_id: int, round_: int) -> str | None:
        """The checked reason kept with the round's newest reply, or None."""
        row = self._one(
            "SELECT reason FROM replies WHERE schedule_id = ? AND round = ? ORDER BY id DESC LIMIT 1",
            (schedule_id, round_),
        )
        return str(row[0]) if row and row[0] is not None else None

    def reply_answered(self, schedule_id: int, round_: int) -> bool:
        """True once the round's reply was answered. Only reads: `answer_reply` records the answer."""
        row = self._one(
            "SELECT 1 FROM reply_answers WHERE schedule_id = ? AND round = ?", (schedule_id, round_)
        )
        return row is not None

    def answer_reply(self, schedule_id: int, round_: int) -> bool:
        """True the first time a round's reply is answered, False after."""
        changed, _ = self._run(
            "INSERT OR IGNORE INTO reply_answers (schedule_id, round, answered_at) VALUES (?, ?, ?)",
            (schedule_id, round_, _now()),
        )
        return changed == 1

    def set_approval(self, schedule_id: int, state: Approval, by: str) -> None:
        if state not in _APPROVALS:
            raise ValueError("unknown approval state")
        _check_by(by)
        self._run(
            "INSERT OR REPLACE INTO approvals (schedule_id, state, decided_by, decided_at)"
            " VALUES (?, ?, ?, ?)",
            (schedule_id, state, by, _now()),
        )

    def get_approval(self, schedule_id: int) -> Approval | None:
        row = self._one("SELECT state FROM approvals WHERE schedule_id = ?", (schedule_id,))
        return row[0] if row else None

    # who asks for a report ------------------------------------------------------------------------------

    def report_list_filled(self) -> bool:
        return self._one("SELECT 1 FROM report_list_filled") is not None

    def fill_report_list(self, entries: list[ReportRequest]) -> None:
        """Put the starting list in, once. A later call changes nothing, so what staff removed stays out."""
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                cursor = self._conn.execute(
                    "INSERT OR IGNORE INTO report_list_filled (id, filled_at) VALUES (1, ?)", (_now(),)
                )
                if cursor.rowcount == 1:
                    for entry in entries:
                        self._conn.execute(_INSERT_REQUEST, _request_row(entry, "the starting list"))
                self._conn.execute("COMMIT")
            except BaseException:
                self._conn.execute("ROLLBACK")
                raise

    def report_list(self) -> list[ReportRequest]:
        """Every entry that stands, oldest first."""
        rows = self._all(
            "SELECT id, level, customer_id, site_id, visit_id, client_group, document, how_often, added_on"
            " FROM report_requests WHERE removed_at IS NULL ORDER BY id"
        )
        names = ("ID", "Level", "CustomerID", "SiteID", "VisitID", "Group", "Document", "When", "AddedOn")
        return [ReportRequest.model_validate(dict(zip(names, row, strict=True))) for row in rows]

    def add_report_request(self, entry: ReportRequest, by: str) -> int | None:
        """Add an entry (its own id is not used); None when the same entry already stands."""
        _check_by(by)
        with self._lock:
            same = self._conn.execute(
                "SELECT 1 FROM report_requests WHERE removed_at IS NULL AND level = ? AND customer_id = ?"
                " AND site_id IS ? AND visit_id IS ? AND document = ? AND how_often = ?",
                (
                    entry.level,
                    entry.customer_id,
                    entry.site_id,
                    entry.visit_id,
                    entry.document,
                    entry.when,
                ),
            ).fetchone()
            if same is not None:
                return None
            cursor = self._conn.execute(_INSERT_REQUEST, _request_row(entry, by))
            return cursor.lastrowid

    def remove_report_request(self, entry_id: int, by: str) -> bool:
        """Take an entry off the list. The row is kept, with who removed it. False when it is not there."""
        _check_by(by)
        changed, _ = self._run(
            "UPDATE report_requests SET removed_at = ?, removed_by = ? WHERE id = ? AND removed_at IS NULL",
            (_now(), by, entry_id),
        )
        return changed == 1
