"""The notice checklist: refuses a draft that holds anything a client must not be sent."""

from __future__ import annotations

import re
from collections.abc import Callable

from redmen_ops.guardrails.redact import contains_email, contains_phone

HEADER = "DRAFT - NOT SENT - STAFF SEND THIS BY HAND"
SIGN_OFF = "Regards,\n[Your name]\nRedmen Fire Protection"
MAX_CHARS = 1800

_CLOCK = re.compile(r"\b\d{1,2}[:.]\d{2}\b|\b\d{1,2}\s?(?:am|pm)\b", re.IGNORECASE)
_PRICE = re.compile(r"\$\s?\d|\b\d[\d,.]*\s+dollars?\b", re.IGNORECASE)
_PROMISE = re.compile(
    r"\b(?:guarantee|guaranteed|promise|we will definitely|without fail|certainly will)\b", re.IGNORECASE
)
_LINK = re.compile(r"https?://|www\.", re.IGNORECASE)
_QUESTION = re.compile(r"\?|\b(?:please confirm|let us know|can you|could you)\b", re.IGNORECASE)
_SYSTEM = re.compile(
    r"\bas an ai\b|language model|json|\bprompt\b|tool call|schedule id|draft id|placeholder", re.IGNORECASE
)
_DAY = re.compile(
    r"\b(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday) \d{1,2} "
    r"(?:January|February|March|April|May|June|July|August|September|October|November|December) \d{4}\b"
    r"|\b\d{4}-\d{2}-\d{2}\b"
)

Facts = dict[str, str]
Rule = Callable[[str, Facts], list[str]]


def _header_and_to(text: str, facts: Facts) -> list[str]:
    lines = text.split("\n")
    problems = []
    if lines[0] != HEADER:
        problems.append("The header line was changed.")
    if len(lines) < 2 or lines[1] != f"To: [{facts['contact_name']}, {facts['site_name']}]":
        problems.append("The To line was changed.")
    if len(lines) < 3 or not lines[2].startswith("Subject:"):
        problems.append("The subject line is missing.")
    return problems


def _clock_time(text: str, facts: Facts) -> list[str]:
    return ["The draft gives a clock time."] if _CLOCK.search(text) else []


def _contact_details(text: str, facts: Facts) -> list[str]:
    problems = []
    if contains_phone(text):
        problems.append("The draft holds a phone number.")
    if contains_email(text):
        problems.append("The draft holds an email address.")
    return problems


def _price(text: str, facts: Facts) -> list[str]:
    return ["The draft mentions a price."] if _PRICE.search(text) else []


def _promise(text: str, facts: Facts) -> list[str]:
    return ["The draft makes a promise."] if _PROMISE.search(text) else []


def _link(text: str, facts: Facts) -> list[str]:
    return ["The draft holds a link."] if _LINK.search(text) else []


def _question(text: str, facts: Facts) -> list[str]:
    return ["The draft asks the client a question."] if _QUESTION.search(text) else []


def _system_wording(text: str, facts: Facts) -> list[str]:
    return ["The draft holds system wording."] if _SYSTEM.search(text) else []


def _technician_and_days(text: str, facts: Facts) -> list[str]:
    problems = []
    if facts["technician_name"] not in text:
        problems.append("The technician's name is missing.")
    kind = facts["kind"]
    if kind == "visit_moved":
        needed = [("old day", facts["old_day"]), ("new day", facts["new_day"])]
    elif kind == "visit_notice":
        needed = [("visit day", facts["visit_day"])]
    else:
        needed = []
    for label, value in needed:
        if value not in text:
            problems.append(f"The {label} is missing.")
    if kind in ("on_the_way", "no_longer_on_the_way"):
        other = [d for d in _DAY.findall(text) if d != facts["visit_day"]]
        if other:
            problems.append("The draft names a day other than today.")
    return problems


def _length(text: str, facts: Facts) -> list[str]:
    return ["The draft is too long."] if len(text) > MAX_CHARS else []


def _sign_off(text: str, facts: Facts) -> list[str]:
    return [] if text.endswith(SIGN_OFF) else ["The sign-off was changed."]


RULES: tuple[Rule, ...] = (
    _header_and_to,
    _clock_time,
    _contact_details,
    _price,
    _promise,
    _link,
    _question,
    _system_wording,
    _technician_and_days,
    _length,
    _sign_off,
)


def check_notice(text: str, facts: Facts) -> list[str]:
    """Problems in plain words; an empty list means the draft passes."""
    return [problem for rule in RULES for problem in rule(text, facts)]
