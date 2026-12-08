"""Removes email addresses and Australian phone numbers from text and records."""

from __future__ import annotations

import html
import re
import unicodedata
from typing import Any

from redmen_ops.guardrails.untrusted import plain_characters

EMAIL_MARK = "[email removed]"
PHONE_MARK = "[phone removed]"

# Keys named as Simpro names them; matched exactly.
DROPPED_KEYS = frozenset({"Email", "CellPhone", "WorkPhone", "AltPhone", "Phone", "PrivateNotes"})

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")

_SEP = r"[ .-]{0,3}"  # up to three separator characters between digit groups
_PHONE = re.compile(
    # not inside a longer number, nor right after a date part such as "2026-" or "15."
    r"(?<![\d+])(?<!\d[-.])(?:"
    # mobiles: 04xx xxx xxx and +61 4xx xxx xxx
    rf"(?:\+61{_SEP}4|04)(?:{_SEP}\d){{8}}"
    # landlines: 0x xxxx xxxx, (0x) xxxx xxxx and +61 x xxxx xxxx
    rf"|(?:\(0[2378]\)|0[2378]){_SEP}\d{{4}}{_SEP}\d{{4}}"
    rf"|\+61{_SEP}[2378]{_SEP}\d{{4}}{_SEP}\d{{4}}"
    # 1300 / 1800 numbers, and 13 xx xx written with spaces or none (never dots or hyphens: dates)
    rf"|1[38]00{_SEP}\d{{3}}{_SEP}\d{{3}}"
    r"|13(?: \d{2} \d{2}|\d{4})"
    r")(?!\d)(?!:\d)"
)


def _plain(text: str) -> str:
    """The text as a reader sees it: entities unescaped, NFKC, hidden characters gone."""
    return plain_characters(unicodedata.normalize("NFKC", html.unescape(text)), keep_newlines=True)


def redact(text: str) -> str:
    """Contact details removed. Text is first normalised (entities, NFKC, hidden characters, odd spaces)."""
    return _PHONE.sub(PHONE_MARK, _EMAIL.sub(EMAIL_MARK, _plain(text)))


def contains_email(text: str) -> bool:
    return _EMAIL.search(_plain(text)) is not None


def contains_phone(text: str) -> bool:
    return _PHONE.search(_plain(text)) is not None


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


def plain_text(text: str) -> str:
    """The text as a reader sees it: entities unescaped, NFKC, hidden characters gone."""
    return _plain(text)
