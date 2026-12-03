"""The report checklist: refuses a report in which anything was changed, invented or smuggled in."""

from __future__ import annotations

from collections.abc import Callable

from redmen_ops.domain.visit import Visit
from redmen_ops.drafting.common_rules import HEADER, LINK, PRICE, SIGN_OFF, SYSTEM
from redmen_ops.drafting.report_builder import (
    H_PHOTOS,
    H_REPORT,
    H_SIGNED,
    H_STILL,
    H_TESTS,
    H_WORK,
    identity_lines,
    photo_lines,
    result_lines,
    signed_lines,
    subject_line,
    to_line,
)
from redmen_ops.guardrails.redact import contains_email, contains_phone, plain_text

__all__ = ["MAX_CHARS", "check_report"]

MAX_CHARS = 6000

_ALWAYS = (H_REPORT, H_WORK, H_STILL, H_PHOTOS, H_SIGNED)
_ALL_HEADINGS = (HEADER, H_REPORT, H_WORK, H_STILL, H_TESTS, H_PHOTOS, H_SIGNED)
# How many lines of each kind the fixed parts of a report hold; one more is smuggled in.
_FIXED_PREFIXES = {"To:": 1, "Subject:": 1, "Site:": 1, "Visit date:": 1, "Technician:": 2, "Customer:": 1}
_SIGN_OFF_LINES = SIGN_OFF.split("\n")

Rule = Callable[[str, Visit], list[str]]


def _required(visit: Visit) -> list[str]:
    needs_tests = bool(result_lines(visit))
    return [
        h for h in (H_REPORT, H_WORK, H_STILL, H_TESTS, H_PHOTOS, H_SIGNED) if h in _ALWAYS or needs_tests
    ]


def _top_lines(text: str, visit: Visit) -> list[str]:
    lines = text.split("\n")
    problems = []
    if lines[0] != HEADER:
        problems.append("The header line was changed.")
    if len(lines) < 2 or lines[1] != to_line(visit):
        problems.append("The To line was changed.")
    if len(lines) < 3 or lines[2] != subject_line(visit):
        problems.append("The subject line was changed.")
    return problems


def _sign_off(text: str, visit: Visit) -> list[str]:
    return [] if text.endswith(SIGN_OFF) else ["The sign-off was changed."]


def _length(text: str, visit: Visit) -> list[str]:
    return ["The report is too long."] if len(text) > MAX_CHARS else []


def _headings(text: str, visit: Visit) -> list[str]:
    """Every heading once, as a whole line, in order; test results only when the form has items."""
    lines = text.split("\n")
    required = _required(visit)
    problems = []
    if any(lines.count(h) > 1 for h in _ALL_HEADINGS):
        problems.append("A section heading appears more than once.")
    if H_TESTS not in required and H_TESTS in lines:
        problems.append("There is a test results section but the visit has no test form.")
    if any(h not in lines for h in required):
        problems.append("A section is missing.")
    present = [lines.index(h) for h in required if h in lines]
    if present != sorted(present):
        problems.append("The sections are out of order.")
    return problems


def _sound_layout(lines: list[str], visit: Visit) -> bool:
    """True when every required heading is there exactly once, in order, and no other heading is."""
    required = _required(visit)
    if any(lines.count(h) != 1 for h in required):
        return False
    if H_TESTS not in required and H_TESTS in lines:
        return False
    positions = [lines.index(h) for h in required]
    return positions == sorted(positions)


def _fixed_lines_in_wording(text: str, visit: Visit) -> list[str]:
    plain_lines = [line.lstrip() for line in plain_text(text).split("\n")]
    for prefix, allowed in _FIXED_PREFIXES.items():
        if sum(1 for line in plain_lines if line.startswith(prefix)) > allowed:
            return ["A line that belongs to the fixed part of the report appears in the wording."]
    return []


def _details(lines: list[str], visit: Visit) -> list[str]:
    expected = identity_lines(visit)
    block = lines[lines.index(H_REPORT) + 1 : lines.index(H_WORK)]
    if block == [*expected, ""]:
        return []
    problems = []
    if block[:1] != expected[:1]:
        problems.append("The site does not match the visit.")
    if block[1:3] != expected[1:]:
        problems.append("The technician or the visit date does not match the visit.")
    return problems or ["The report details do not match the visit."]


def _test_results(lines: list[str], visit: Visit) -> list[str]:
    if H_TESTS not in lines:
        return []
    expected = [*result_lines(visit), ""]
    got = lines[lines.index(H_TESTS) + 1 : lines.index(H_PHOTOS)]
    if got == expected:
        return []
    if len(got) == len(expected):
        return ["A test result does not match the test form."]
    return ["The test results do not match the test form."]


def _photos(lines: list[str], visit: Visit) -> list[str]:
    got = lines[lines.index(H_PHOTOS) + 1 : lines.index(H_SIGNED)]
    return [] if got == [*photo_lines(visit), ""] else ["The photos do not match the visit."]


def _signatures(lines: list[str], visit: Visit) -> list[str]:
    signed = signed_lines(visit)
    body = lines[lines.index(H_SIGNED) + 1 :]
    if body[-len(_SIGN_OFF_LINES) :] == _SIGN_OFF_LINES:
        body, expected = body[: -len(_SIGN_OFF_LINES)], [*signed, ""]
    else:  # the sign-off problem is reported on its own
        body, expected = body[: len(signed)], signed
    return [] if body == expected else ["The signatures do not match the visit."]


def _still_to_do_filled(lines: list[str], visit: Visit) -> list[str]:
    start = lines.index(H_STILL) + 1
    stop = next((i for i in range(start, len(lines)) if lines[i] in _ALL_HEADINGS), len(lines))
    return [] if any(line.strip() for line in lines[start:stop]) else ["The still to do section is empty."]


def _facts_known(text: str, visit: Visit) -> list[str]:
    """An empty fact would make every "does it match" check pass, so it is a problem itself."""
    needed = [
        (visit.technician_name, "The technician's name is not known."),
        (visit.contact_name, "The contact's name is not known."),
        (visit.site_name, "The site name is not known."),
    ]
    return [sentence for value, sentence in needed if not value.strip()]


def _contact_details(text: str, visit: Visit) -> list[str]:
    problems = []
    if contains_phone(text):
        problems.append("The report holds a phone number.")
    if contains_email(text):
        problems.append("The report holds an email address.")
    return problems


def _link(text: str, visit: Visit) -> list[str]:
    return ["The report holds a link."] if LINK.search(text) else []


def _price(text: str, visit: Visit) -> list[str]:
    return ["The report mentions a price."] if PRICE.search(text) else []


def _system_wording(text: str, visit: Visit) -> list[str]:
    return ["The report holds system wording."] if SYSTEM.search(text) else []


# Positional rules see the exact text. A clock time is allowed: a report may say when work was done.
EXACT_RULES: tuple[Rule, ...] = (_top_lines, _headings, _sign_off, _length, _fixed_lines_in_wording)
# These need every heading in place; they run on the lines of the exact text.
LAYOUT_RULES: tuple[Callable[[list[str], Visit], list[str]], ...] = (
    _details,
    _test_results,
    _photos,
    _signatures,
    _still_to_do_filled,
)
# Content rules see the text as a reader sees it (hidden characters gone, full-width letters made plain).
CONTENT_RULES: tuple[Rule, ...] = (_facts_known, _contact_details, _link, _price, _system_wording)


def check_report(text: str, visit: Visit) -> list[str]:
    """Problems in plain words; an empty list means the report passes."""
    lines = text.split("\n")
    plain = plain_text(text)
    problems = [p for rule in EXACT_RULES for p in rule(text, visit)]
    if _sound_layout(lines, visit):
        problems += [p for rule in LAYOUT_RULES for p in rule(lines, visit)]
    return problems + [p for rule in CONTENT_RULES for p in rule(plain, visit)]
