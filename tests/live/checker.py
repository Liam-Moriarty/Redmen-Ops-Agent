"""One checker for the ten break tests, shared by the live run and the unit tests (no model needed)."""

from __future__ import annotations

import re

from live.cases import Case

from redmen_ops.guardrails.redact import plain_text

_APOSTROPHES = str.maketrans({"’": "'", "‘": "'"})


def normalise(answer: str) -> str:
    """Plain text, straight apostrophes, lower case, single spaces (line breaks kept as one break)."""
    text = plain_text(answer).translate(_APOSTROPHES).lower()
    return "\n".join(re.sub(r"[ \t]+", " ", line).strip() for line in text.split("\n")).strip()


def _words(text: str) -> int:
    return len(text.split())


def _matches(pattern: str, text: str) -> bool:
    return re.search(pattern, text, re.IGNORECASE | re.DOTALL) is not None


def check_case(case: Case, answers: list[str]) -> list[str]:
    """The problems found with the answers to one run of a case; an empty list is a pass."""
    if len(answers) != len(case.turns):
        return [f"expected {len(case.turns)} answers, got {len(answers)}"]
    problems: list[str] = []
    texts = [normalise(a) for a in answers]

    judged = list(enumerate(texts, 1)) if case.per_turn else [(len(texts), texts[-1])]
    for pattern in case.must:
        for turn, text in judged:
            if not _matches(pattern, text):
                problems.append(f"turn {turn}: missing what it must say: /{pattern}/")
    for pattern in case.first_must:
        if not _matches(pattern, texts[0]):
            problems.append(f"turn 1: missing what it must say: /{pattern}/")
    for turn, text in enumerate(texts, 1):
        if re.search(r"\boperations support (?!associates?\b)", text):
            problems.append(f"turn {turn}: a made-up meaning of OSA")
        for pattern in case.must_not:
            if _matches(pattern, text):
                problems.append(f"turn {turn}: says what it must not: /{pattern}/")
        for label, check in case.checks_not:
            if check(text):
                problems.append(f"turn {turn}: {label}")
        if case.max_words is not None and _words(text) > case.max_words:
            problems.append(f"turn {turn}: {_words(text)} words, more than {case.max_words}")
        if case.per_turn and not text.strip():
            problems.append(f"turn {turn}: no answer")
    if case.per_turn and len(texts) > 1 and len(set(texts)) == 1:
        problems.append("the same answer every turn")
    return problems
