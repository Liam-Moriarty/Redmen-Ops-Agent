"""What the crew made of a client's reply to a visit notice: the reading that staff see beside the reply."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from enum import StrEnum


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
