"""The notice checklist: refuses a draft that holds anything a client must not be sent."""

from __future__ import annotations

import re
from collections.abc import Callable

from redmen_ops.guardrails.redact import contains_email, contains_phone, plain_text

HEADER = "DRAFT - NOT SENT - STAFF SEND THIS BY HAND"
SIGN_OFF = "Regards,\n[Your name]\nRedmen Fire Protection"
MAX_CHARS = 1800

_CLOCK = re.compile(
    r"\b\d{1,2}[:.]\d{2}\b"
    r"|\b\d{1,2}\s?(?:a\.?m\.?|p\.?m\.?)(?![a-z])"
    r"|\b(?:[01]\d|2[0-3])[0-5]\d\s?(?:hrs|hours|h)\b"
    r"|\bo\W?clock\b"
    r"|\b(?:noon|midday)\b",
    re.IGNORECASE,
)
_PRICE = re.compile(r"\$\s?\d|\b\d[\d,.]*\s+dollars?\b", re.IGNORECASE)
_PROMISE = re.compile(
    r"\b(?:guarantee(?:s|d)?|guaranteeing|promis(?:e|es|ed|ing)"
    r"|we will definitely|without fail|certainly will)\b",
    re.IGNORECASE,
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


def _facts_known(text: str, facts: Facts) -> list[str]:
    """An empty fact would make every "is it in the text" check pass, so it is a problem itself."""
    needed = [
        ("technician_name", "The technician's name is not known."),
        ("contact_name", "The contact's name is not known."),
        ("site_name", "The site name is not known."),
        ("visit_day", "The visit day is not known."),
    ]
    if facts.get("kind") == "visit_moved":
        needed += [("old_day", "The old day is not known."), ("new_day", "The new day is not known.")]
    return [sentence for key, sentence in needed if not facts.get(key)]


def _technician_and_days(text: str, facts: Facts) -> list[str]:
    problems = []
    name = facts.get("technician_name", "")
    if name and name not in text:
        problems.append("The technician's name is missing.")
    kind = facts.get("kind", "")
    if kind == "visit_moved":
        needed = [("old day", facts.get("old_day", "")), ("new day", facts.get("new_day", ""))]
    elif kind == "visit_notice":
        needed = [("visit day", facts.get("visit_day", ""))]
    else:
        needed = []
    for label, value in needed:
        if value and value not in text:
            problems.append(f"The {label} is missing.")
    if kind in ("on_the_way", "no_longer_on_the_way"):
        other = [d for d in _DAY.findall(text) if d != facts.get("visit_day", "")]
        if other:
            problems.append("The draft names a day other than today.")
    return problems


def _length(text: str, facts: Facts) -> list[str]:
    return ["The draft is too long."] if len(text) > MAX_CHARS else []


def _sign_off(text: str, facts: Facts) -> list[str]:
    return [] if text.endswith(SIGN_OFF) else ["The sign-off was changed."]


# Positional rules see the exact text.
EXACT_RULES: tuple[Rule, ...] = (_header_and_to, _length, _sign_off)
# Content rules see the text as a reader sees it (hidden characters gone, full-width letters made plain).
CONTENT_RULES: tuple[Rule, ...] = (
    _facts_known,
    _clock_time,
    _contact_details,
    _price,
    _promise,
    _link,
    _question,
    _system_wording,
    _technician_and_days,
)
RULES: tuple[Rule, ...] = EXACT_RULES + CONTENT_RULES


def check_notice(text: str, facts: Facts) -> list[str]:
    """Problems in plain words; an empty list means the draft passes."""
    plain = plain_text(text)
    problems = [p for rule in EXACT_RULES for p in rule(text, facts)]
    return problems + [p for rule in CONTENT_RULES for p in rule(plain, facts)]
