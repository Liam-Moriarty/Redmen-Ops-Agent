"""Removes email addresses and Australian phone numbers from text and records."""

from __future__ import annotations

import re
from typing import Any

EMAIL_MARK = "[email removed]"
PHONE_MARK = "[phone removed]"

# Keys named as Simpro names them; matched exactly.
DROPPED_KEYS = frozenset({"Email", "CellPhone", "WorkPhone", "AltPhone", "Phone", "PrivateNotes"})

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")

_SEP = r"[ .-]?"
_PHONE = re.compile(
    r"(?<![\w+])(?:"
    # mobiles: 04xx xxx xxx and +61 4xx xxx xxx
    rf"(?:\+61{_SEP}4|04)(?:{_SEP}\d){{8}}"
    # landlines: 0x xxxx xxxx, (0x) xxxx xxxx and +61 x xxxx xxxx
    rf"|(?:\(0[2378]\)|0[2378]){_SEP}\d{{4}}{_SEP}\d{{4}}"
    rf"|\+61{_SEP}[2378]{_SEP}\d{{4}}{_SEP}\d{{4}}"
    # 1300 / 1800 numbers and six-digit 13 numbers
    rf"|1[38]00{_SEP}\d{{3}}{_SEP}\d{{3}}"
    rf"|13{_SEP}\d{{2}}{_SEP}\d{{2}}"
    r")(?![\w:])"
)


def redact(text: str) -> str:
    return _PHONE.sub(PHONE_MARK, _EMAIL.sub(EMAIL_MARK, text))


def redact_record(value: Any) -> Any:
    """A copy of `value` with contact details removed at any depth; the input is never changed."""
    if isinstance(value, str):
        return redact(value)
    if isinstance(value, dict):
        return {k: redact_record(v) for k, v in value.items() if k not in DROPPED_KEYS}
    if isinstance(value, list):
        return [redact_record(v) for v in value]
    if isinstance(value, tuple):
        return tuple(redact_record(v) for v in value)
    return value
