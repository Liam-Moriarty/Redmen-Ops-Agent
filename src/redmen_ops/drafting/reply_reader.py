"""What the crew made of a client's reply to a visit notice: the reading that staff see beside the reply."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from functools import cache
from typing import Any

from google.adk.agents import LlmAgent
from redadair_hub_agent import run_adk

from redmen_ops.drafting.review_loop import AdkRunner, build_agent, run_model
from redmen_ops.guardrails.redact import redact
from redmen_ops.guardrails.untrusted import clean_text, wrap
from redmen_ops.rules import NoticeRules, Rules

_FENCE = re.compile(r"^```[A-Za-z]*[ \t]*\n(.*?)\n?```[ \t]*$", re.DOTALL)
_SPACES = re.compile(r"\s+")
_ISO_DAY = re.compile(r"\d{4}-\d{2}-\d{2}")


class Outcome(StrEnum):
    APPROVED = "approved"
    NOT_APPROVED = "not_approved"
    DECLINED = "declined"
    NEW_DATE = "new_date"
    MORE_NOTICE = "more_notice"
    NOT_CLEAR = "not_clear"


@dataclass(frozen=True)
class ReplyReading:
    outcome: Outcome
    reason: str | None
    asked_for: date | None


NOT_CLEAR = ReplyReading(Outcome.NOT_CLEAR, None, None)


def clean_reply(text: str, rules: NoticeRules) -> str:
    """A pasted reply as plain text: contact details redacted, cut to the length the rules allow."""
    return clean_text(
        redact(clean_text(text, max_chars=rules.reply_max_chars)), max_chars=rules.reply_max_chars
    )


def _checked_reason(value: Any, reply: str) -> str | None:
    """The reason only if the client wrote it as whole words; returned in the client's own wording."""
    if not isinstance(value, str):
        return None
    words = value.split()
    if not words:
        return None
    pattern = r"(?<!\w)" + r"\s+".join(re.escape(w) for w in words) + r"(?!\w)"
    found = re.search(pattern, _SPACES.sub(" ", reply), re.IGNORECASE)
    return found.group(0) if found else None


def _checked_day(value: Any, today: date, working_days: tuple[int, ...]) -> date | None:
    if not isinstance(value, str) or not _ISO_DAY.fullmatch(value.strip()):
        return None
    try:
        day = date.fromisoformat(value.strip())
    except ValueError:
        return None
    return day if day > today and day.weekday() in working_days else None


def check_reading(
    raw: dict[str, Any], reply: str, today: date, working_days: tuple[int, ...]
) -> ReplyReading:
    """The model's answer, checked in plain code. It never invents a quote or a day."""
    try:
        outcome = Outcome(str(raw.get("outcome")))
    except ValueError:
        return NOT_CLEAR
    day = _checked_day(raw.get("date"), today, working_days) if outcome is Outcome.NEW_DATE else None
    return ReplyReading(outcome, _checked_reason(raw.get("reason"), reply), day)


@cache
def _reader() -> LlmAgent:
    return build_agent(
        "reply_reader",
        "reply_reader.v1.md",
        "Reads a client's reply to a visit notice and says what the client means.",
    )


def build_reply_reader() -> LlmAgent:
    return _reader()


def _parse(answer: str) -> dict[str, Any] | None:
    text = answer.strip()
    fenced = _FENCE.match(text)
    if fenced:
        text = fenced.group(1)
    try:
        data = json.loads(text)
    except Exception:  # a ValueError, or a RecursionError from deeply nested text
        return None
    return data if isinstance(data, dict) else None


def _message(reply: str, today: date) -> str:
    """Today's date is written by the code, outside the record, so "next Tuesday" or "the 20th" can be
    turned into a day. The code still checks the day the model gives back."""
    day = f"{today:%A} {today.day} {today:%B %Y}"
    return f"Today is {day} ({today.isoformat()}).\n\n{wrap('CLIENT REPLY', reply)}"


async def read_reply(reply: str, today: date, rules: Rules, runner: AdkRunner = run_adk) -> ReplyReading:
    """One model call that says what a client's reply means. Any failure is NOT_CLEAR; staff then decide."""
    text = clean_reply(reply, rules.notice)
    if not text:
        return NOT_CLEAR
    try:
        answer = await run_model(runner, build_reply_reader(), _message(text, today))
    except Exception:
        return NOT_CLEAR
    raw = _parse(answer)
    if raw is None:
        return NOT_CLEAR
    try:
        return check_reading(raw, text, today, rules.scheduling.working_days)
    except Exception:
        return NOT_CLEAR
