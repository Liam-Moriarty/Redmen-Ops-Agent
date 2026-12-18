"""The notice checklist: refuses a draft that holds anything a client must not be sent."""

from __future__ import annotations

import re
from collections.abc import Callable

from redmen_ops.drafting.common_rules import LINK, PRICE, SIGN_OFF, SYSTEM, old_header_problems
from redmen_ops.guardrails.redact import contains_email, contains_phone, plain_text

__all__ = ["DECLINED_TO", "MAX_CHARS", "RULES", "SIGN_OFF", "check_notice"]

MAX_CHARS = 1800
DECLINED_TO = "The KAM and the CEA (staff add the addresses)"
_NO_TECHNICIAN_KINDS = ("ask_why", "declined")

_CLOCK = re.compile(
    r"\b\d{1,2}[:.]\d{2}\b"
    r"|\b\d{1,2}\s?(?:a\.?m\.?|p\.?m\.?)(?![a-z])"
    r"|\b(?:[01]\d|2[0-3])[0-5]\d\s?(?:hrs|hours|h)\b"
    r"|\bo\W?clock\b"
    r"|\b(?:noon|midday)\b",
    re.IGNORECASE,
)
_PROMISE = re.compile(
    r"\b(?:guarantee(?:s|d)?|guaranteeing|promis(?:e|es|ed|ing)"
    r"|we will definitely|without fail|certainly will)\b",
    re.IGNORECASE,
)
_QUESTION = re.compile(r"\?|\b(?:please confirm|let us know|can you|could you)\b", re.IGNORECASE)
_DAY = re.compile(
    r"\b(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday) \d{1,2} "
    r"(?:January|February|March|April|May|June|July|August|September|October|November|December) \d{4}\b"
    r"|\b\d{4}-\d{2}-\d{2}\b"
)

Facts = dict[str, str]
Rule = Callable[[str, Facts], list[str]]


def _to_and_subject(text: str, facts: Facts) -> list[str]:
    lines = text.split("\n")
    problems = []
    expected = (
        f"To: {DECLINED_TO}"
        if facts.get("kind") == "declined"
        else f"To: [{facts['contact_name']}, {facts['site_name']}]"
    )
    if lines[0] != expected:
        problems.append("The To line was changed.")
    if len(lines) < 2 or not lines[1].startswith("Subject:"):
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
    return ["The draft mentions a price."] if PRICE.search(text) else []


def _promise(text: str, facts: Facts) -> list[str]:
    return ["The draft makes a promise."] if _PROMISE.search(text) else []


def _link(text: str, facts: Facts) -> list[str]:
    return ["The draft holds a link."] if LINK.search(text) else []


def _question(text: str, facts: Facts) -> list[str]:
    return ["The draft asks the client a question."] if _QUESTION.search(text) else []


def _system_wording(text: str, facts: Facts) -> list[str]:
    return ["The draft holds system wording."] if SYSTEM.search(text) else []


def _facts_known(text: str, facts: Facts) -> list[str]:
    """An empty fact would make every "is it in the text" check pass, so it is a problem itself."""
    kind = facts.get("kind")
    needed = [
        ("contact_name", "The contact's name is not known."),
        ("site_name", "The site name is not known."),
        ("visit_day", "The visit day is not known."),
    ]
    if kind not in _NO_TECHNICIAN_KINDS:
        needed.insert(0, ("technician_name", "The technician's name is not known."))
    if kind == "declined":
        needed.append(("job_number", "The job number is not known."))
    if kind == "visit_moved":
        needed += [("old_day", "The old day is not known."), ("new_day", "The new day is not known.")]
    return [sentence for key, sentence in needed if not facts.get(key)]


def _technician_and_days(text: str, facts: Facts) -> list[str]:
    problems = []
    name = facts.get("technician_name", "")
    kind = facts.get("kind", "")
    if name and kind not in _NO_TECHNICIAN_KINDS and name not in text:
        problems.append("The technician's name is missing.")
    if kind == "visit_moved":
        needed = [("old day", facts.get("old_day", "")), ("new day", facts.get("new_day", ""))]
    elif kind in ("visit_notice", "ask_why", "declined", "test_sheet"):
        needed = [("visit day", facts.get("visit_day", ""))]
        if kind == "declined":
            needed.append(("job number", facts.get("job_number", "")))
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


def _old_header(text: str, facts: Facts) -> list[str]:
    return old_header_problems(text)


def _length(text: str, facts: Facts) -> list[str]:
    return ["The draft is too long."] if len(text) > MAX_CHARS else []


def _sign_off(text: str, facts: Facts) -> list[str]:
    return [] if text.endswith(SIGN_OFF) else ["The sign-off was changed."]


# Positional rules see the exact text.
EXACT_RULES: tuple[Rule, ...] = (_to_and_subject, _length, _sign_off)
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
    _old_header,
)
RULES: tuple[Rule, ...] = EXACT_RULES + CONTENT_RULES


# The declined email quotes the client's own words, so these rules do not read the quoted line.
_QUOTE_EXEMPT: tuple[Rule, ...] = (_clock_time, _price, _promise, _link, _question)
_REASON_LINE = "Reason given by the client:"


def _split_reason(plain: str, facts: Facts) -> tuple[str, list[str]]:
    """The text without the one exact quoted-reason line, and a problem if that line is not exactly right."""
    reason = facts.get("reason") or "No reason given"
    expected = plain_text(f'{_REASON_LINE} "{reason}"')
    lines = plain.split("\n")
    marked = [line for line in lines if line.startswith(_REASON_LINE)]
    if marked != [expected]:
        return plain, ["The line quoting the client's reason was changed."]
    return "\n".join(line for line in lines if line != expected), []


def check_notice(text: str, facts: Facts) -> list[str]:
    """Problems in plain words; an empty list means the draft passes."""
    plain = plain_text(text)
    problems = [p for rule in EXACT_RULES for p in rule(text, facts)]
    outside = plain
    if facts.get("kind") == "declined":
        outside, quote_problems = _split_reason(plain, facts)
        problems += quote_problems
    for rule in CONTENT_RULES:
        problems += rule(outside if rule in _QUOTE_EXEMPT else plain, facts)
    return problems
