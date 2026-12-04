"""The rules Visit watch works by, read from `rules.v1.toml`. Numbers and wording live in the file."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from datetime import time
from pathlib import Path

from redmen_ops.domain.simpro_models import Job

RULES_FILE = Path(__file__).with_name("rules.v1.toml")
_FALLBACK = "general"


@dataclass(frozen=True)
class JobKind:
    keywords: tuple[str, ...]
    notice_line: str
    needs_test_form: bool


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

    def _matching_kinds(self, job: Job) -> list[str]:
        text = " ".join([job.name, *(tag.name for tag in job.tags)]).lower()
        return [
            name
            for name, kind in self.job_kinds.items()
            if any(word.lower() in text for word in kind.keywords)
        ]

    def job_kind_of(self, job: Job) -> str:
        """The first kind, in the file's order, whose keywords appear in the job name or a tag."""
        found = self._matching_kinds(job)
        return found[0] if found else _FALLBACK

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
    )
