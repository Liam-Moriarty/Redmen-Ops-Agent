"""Patterns shared by the notice checklist and the report checklist."""

from __future__ import annotations

import re

# The first line of every draft saved before 4 Dec 2026. New drafts do not carry it.
OLD_HEADER = "DRAFT - NOT SENT - STAFF SEND THIS BY HAND"
OLD_HEADER_PROBLEM = "The draft still holds the 'draft, not sent' line."
_OLD_HEADER_TEXT = re.compile(r"draft - not sent", re.IGNORECASE)
SIGN_OFF = "Regards,\n[Your name]\nRedmen Fire Protection"

PRICE = re.compile(
    r"\$\s{0,2}\d|\baud\s?\d|\b\d[\d,.]*\s?aud\b|\b\d[\d,.]*\s+(?:dollars?|bucks?)\b",
    re.IGNORECASE,
)
LINK = re.compile(r"https?://|www\.", re.IGNORECASE)
SYSTEM = re.compile(
    r"\bas an ai\b|language model|json|\bprompt\b|tool call|schedule id|draft id|placeholder", re.IGNORECASE
)


def old_header_problems(plain: str) -> list[str]:
    """A draft is pasted into an email to a client, so the old "draft, not sent" line must never be in it."""
    return [OLD_HEADER_PROBLEM] if _OLD_HEADER_TEXT.search(plain) else []


def strip_old_header(text: str) -> str:
    """A draft saved before the line was removed starts with it; drop that one leading line."""
    first, sep, rest = text.partition("\n")
    return rest if sep and first == OLD_HEADER else text
