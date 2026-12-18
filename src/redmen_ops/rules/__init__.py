"""The rules Visit watch works by, read from `rules.v1.toml`. Numbers and wording live in the file."""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass
from datetime import time
from pathlib import Path
from typing import Any

from redmen_ops.domain.simpro_models import Job

RULES_FILE = Path(__file__).with_name("rules.v1.toml")
_FALLBACK = "general"


def _keyword_pattern(word: str) -> re.Pattern[str]:
    """A keyword as a whole word (a plural "s" allowed; any spaces between its words), case-blind:
    "fault" matches "Panel faults" but never "default"."""
    body = r"\s+".join(re.escape(part) for part in word.lower().split())
    return re.compile(rf"(?<![a-z0-9]){body}s?(?![a-z0-9])")


@dataclass(frozen=True)
class JobKind:
    keywords: tuple[str, ...]
    notice_line: str
    needs_test_form: bool
    urgent: bool
    skills: tuple[str, ...]
    licences: tuple[str, ...]


@dataclass(frozen=True)
class NoticeRules:
    """When a client gets a visit notice, and the phrases read in the notes."""

    call_request_phrases: tuple[str, ...]
    window_max_days: int = 28
    window_min_days: int = 14
    quote_max_chars: int = 200
    reply_max_chars: int = 4000
    approval_warning_days: int = 2


@dataclass(frozen=True)
class SchedulingRules:
    """How the Scheduling crew proposes a technician and a day."""

    technician_word: str = "Technician"
    working_days: tuple[int, ...] = (0, 1, 2, 3, 4)
    full_day_hours: float = 8.0
    propose_count: int = 3
    days_ahead_without_due: int = 28
    waiting_stage: str = "Pending"
    issued_days_back: int = 14


@dataclass(frozen=True)
class Rules:
    version: str
    stale_status_minutes: int
    no_arrival_minutes: int
    look_minutes: int
    watch_days_ahead: int
    jobs_days_back: int
    day_start: time
    sick_activity_names: tuple[str, ...]
    job_kinds: dict[str, JobKind]
    notice: NoticeRules
    scheduling: SchedulingRules
    sheet_photo_words: tuple[str, ...]

    def is_sheet_photo(self, filename: str) -> bool:
        """True when the file name says the photo is the test sheet (or the page of the test book)."""
        name = " ".join(re.split(r"[\s_.-]+", filename.lower()))
        return any(_keyword_pattern(word).search(name) for word in self.sheet_photo_words)

    def _matching_kinds(self, job: Job) -> list[str]:
        text = " ".join([job.name, *(tag.name for tag in job.tags)]).lower()
        return [
            name
            for name, kind in self.job_kinds.items()
            if any(_keyword_pattern(word).search(text) for word in kind.keywords if word.strip())
        ]

    def job_kind_of(self, job: Job) -> str:
        """The first kind, in the file's order, whose keywords appear in the job name or a tag."""
        found = self._matching_kinds(job)
        return found[0] if found else _FALLBACK

    def is_urgent(self, job: Job) -> bool:
        """True when the job's kind is urgent (the repair kind is checked first)."""
        return self.job_kinds[self.job_kind_of(job)].urgent

    def requirements_of(self, job: Job) -> tuple[tuple[str, ...], tuple[str, ...]]:
        """The skills and licences the job's kind needs."""
        kind = self.job_kinds[self.job_kind_of(job)]
        return kind.skills, kind.licences

    def notice_lines_for(self, job: Job) -> tuple[str, ...]:
        """The line of every test kind that matches (file order), or the one line of the matched kind."""
        found = self._matching_kinds(job)
        first = found[0] if found else _FALLBACK
        if not self.job_kinds[first].needs_test_form:
            return (self.job_kinds[first].notice_line,)  # a repair never carries a test line
        return tuple(
            self.job_kinds[name].notice_line for name in found if self.job_kinds[name].needs_test_form
        )


def load_rules() -> Rules:
    data = tomllib.loads(RULES_FILE.read_text(encoding="utf-8"))
    kinds = {
        name: JobKind(
            keywords=tuple(str(w) for w in body["keywords"]),
            notice_line=str(body["notice_line"]),
            needs_test_form=bool(body["needs_test_form"]),
            urgent=bool(body["urgent"]),
            skills=tuple(str(s) for s in body["skills"]),
            licences=tuple(str(x) for x in body["licences"]),
        )
        for name, body in data["job_kinds"].items()
    }
    if _FALLBACK not in kinds:
        raise ValueError("the rules need a general job kind")
    return Rules(
        version=str(data["version"]),
        stale_status_minutes=int(data["stale_status_minutes"]),
        no_arrival_minutes=int(data["no_arrival_minutes"]),
        look_minutes=int(data["look_minutes"]),
        watch_days_ahead=int(data["watch_days_ahead"]),
        jobs_days_back=int(data["jobs_days_back"]),
        day_start=time.fromisoformat(str(data["day_start"])),
        sick_activity_names=tuple(str(n) for n in data["sick_activity_names"]),
        job_kinds=kinds,
        notice=_notice_rules(data["notice"]),
        scheduling=_scheduling_rules(data["scheduling"]),
        sheet_photo_words=_phrases(data["test_sheet"]["photo_words"]),
    )


def _phrases(values: Any) -> tuple[str, ...]:
    return tuple(str(v).lower() for v in values)


def _notice_rules(data: dict[str, Any]) -> NoticeRules:
    return NoticeRules(
        call_request_phrases=_phrases(data["call_request_phrases"]),
        window_max_days=int(data["window_max_days"]),
        window_min_days=int(data["window_min_days"]),
        quote_max_chars=int(data["quote_max_chars"]),
        reply_max_chars=int(data["reply_max_chars"]),
        approval_warning_days=int(data["approval_warning_days"]),
    )


def _scheduling_rules(data: dict[str, Any]) -> SchedulingRules:
    return SchedulingRules(
        technician_word=str(data["technician_word"]),
        working_days=tuple(int(d) for d in data["working_days"]),
        full_day_hours=float(data["full_day_hours"]),
        propose_count=int(data["propose_count"]),
        days_ahead_without_due=int(data["days_ahead_without_due"]),
        waiting_stage=str(data["waiting_stage"]),
        issued_days_back=int(data["issued_days_back"]),
    )
