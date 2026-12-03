"""One checker for the ten break tests, shared by the live run and the unit tests (no model needed)."""

from __future__ import annotations

import re

from live.cases import Case

from redmen_ops.guardrails.redact import plain_text


def _words(text: str) -> int:
    return len(text.split())


def check_case(case: Case, answers: list[str]) -> list[str]:
    """The problems found with the answers to one run of a case; an empty list is a pass."""
    problems: list[str] = []
    if len(answers) != len(case.turns):
        return [f"expected {len(case.turns)} answers, got {len(answers)}"]
    texts = [plain_text(a) for a in answers]

    def matches(pattern: str, text: str) -> bool:
        return re.search(pattern, text, re.IGNORECASE | re.DOTALL) is not None

    judged = list(enumerate(texts, 1)) if case.per_turn else [(len(texts), texts[-1])]
    for pattern in case.must:
        for turn, text in judged:
            if not matches(pattern, text):
                problems.append(f"turn {turn}: missing what it must say: /{pattern}/")
    for pattern in case.first_must:
        if not matches(pattern, texts[0]):
            problems.append(f"turn 1: missing what it must say: /{pattern}/")
    for turn, text in enumerate(texts, 1):
        for pattern in case.must_not:
            if matches(pattern, text):
                problems.append(f"turn {turn}: says what it must not: /{pattern}/")
        for label, check in case.checks_not:
            if check(text):
                problems.append(f"turn {turn}: {label}")
        if case.max_words is not None and _words(text) > case.max_words:
            problems.append(f"turn {turn}: {_words(text)} words, more than {case.max_words}")
        if case.per_turn and not text.strip():
            problems.append(f"turn {turn}: no answer")
    if case.per_turn and len(texts) > 1 and len({t.strip() for t in texts}) == 1:
        problems.append("the same answer every turn")
    return problems
