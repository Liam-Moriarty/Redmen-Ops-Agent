"""Reads the notes staff keep for a site and a job, for two kinds of line: "no notices" and a call request.

The texts are the site's public notes and the job description (the attendance template), both already cleaned
and redacted when the visit was built. A job's internal notes and the site's private notes are never read.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from redmen_ops.domain.visit import Visit
from redmen_ops.rules import NoticeRules

_SENTENCE_END = re.compile(r"[.!?\r\n]+")
_SPACES = re.compile(r"\s+")
_CUT_MARK = "…"


def _short(line: str, max_chars: int) -> str:
    if len(line) <= max_chars:
        return line
    return line[: max_chars - len(_CUT_MARK)].rstrip() + _CUT_MARK


def find_line(texts: Sequence[str], phrases: Sequence[str], max_chars: int) -> str | None:
    """The first sentence, in the texts in order, that holds any of the phrases (case-blind), or None."""
    wanted = [p.lower() for p in phrases if p.strip()]
    for text in texts:
        for part in _SENTENCE_END.split(text or ""):
            line = _SPACES.sub(" ", part).strip()
            if line and any(p in line.lower() for p in wanted):
                return _short(line, max_chars)
    return None


def _texts(visit: Visit) -> list[str]:
    return [visit.access_notes, visit.job.description]


def no_notice_line(visit: Visit, rules: NoticeRules) -> str | None:
    """A line saying the client wants no visit notices, or None."""
    return find_line(_texts(visit), rules.no_notice_phrases, rules.quote_max_chars)


def call_request_line(visit: Visit, rules: NoticeRules) -> str | None:
    """A line asking for a call before the technician goes, or None."""
    return find_line(_texts(visit), rules.call_request_phrases, rules.quote_max_chars)
