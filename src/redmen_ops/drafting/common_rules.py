"""Patterns shared by the notice checklist and the report checklist."""

from __future__ import annotations

import re

HEADER = "DRAFT - NOT SENT - STAFF SEND THIS BY HAND"
SIGN_OFF = "Regards,\n[Your name]\nRedmen Fire Protection"

PRICE = re.compile(
    r"\$\s{0,2}\d|\baud\s?\d|\b\d[\d,.]*\s?aud\b|\b\d[\d,.]*\s+(?:dollars?|bucks?)\b",
    re.IGNORECASE,
)
LINK = re.compile(r"https?://|www\.", re.IGNORECASE)
SYSTEM = re.compile(
    r"\bas an ai\b|language model|json|\bprompt\b|tool call|schedule id|draft id|placeholder", re.IGNORECASE
)
