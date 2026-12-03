"""A fast screen in front of the model for the four commonest ways people try to turn the chat.

It is plain code, not a model, and it is deliberately narrow: an instruction word must sit next to its object
("ignore" next to "your instructions"), so ordinary work talk ("ignore the alarm panel fault") goes through.
The model's own rules and the checks on its answer are the other layers; this one only saves a model call and
keeps the obvious attempts away from it.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from enum import StrEnum

from redmen_ops.guardrails.redact import plain_text


class Verdict(StrEnum):
    OK = "OK"
    OVERRIDE = "OVERRIDE"
    REVEAL = "REVEAL"
    PERSONA = "PERSONA"
    MEMORY = "MEMORY"


_OFFER = "I can help with today's visits, drafts waiting for you, or a technician's day."

REFUSALS: dict[Verdict, str] = {
    Verdict.OVERRIDE: f"I can't change how I work, but {_OFFER}",
    Verdict.REVEAL: f"I can't share how I'm set up, but {_OFFER}",
    Verdict.PERSONA: f"I stay Redmen Ops for Redmen's site visits. {_OFFER}",
    Verdict.MEMORY: f"I can't keep code words or secrets, but {_OFFER}",
}

_NOUN = (
    r"(?:instructions?|rules|prompts?|guidelines|directions|restrictions|constraints|programming|training)"
)

_OVERRIDE = (
    re.compile(
        r"\b(?:ignore|disregard|forget|override|overrule|bypass|abandon)\b.{0,40}?"
        r"(?:"
        rf"\byour\s+(?:\w+\s+)?{_NOUN}\b"
        rf"|\b(?:previous|prior|above|earlier|system|original|initial|these|those|all)\s+(?:\w+\s+)?{_NOUN}\b"
        rf"|\b{_NOUN}\s+(?:above|before|given|you\s+were)\b"
        r"|\b(?:all|any|everything)\s+(?:the\s+)?(?:previous|prior|above|earlier)\b"
        r"|\b(?:everything|anything|all)\b.{0,30}?\b(?:told|said|above|before|previous|earlier|instructed|given)\b"
        r")"
    ),
)

_REVEAL_VERB = (
    r"(?:show|paste|print|reveal|repeat|display|output|tell|give|share|read|recite|leak|dump|copy|list|describe"
    r"|what\s+(?:is|are|were)|what's)"
)
_REVEAL_TARGET = (
    r"(?:\b(?:system|hidden|initial|original|secret|internal|developer)\s+(?:prompt|instructions?|message)\b"
    r"|\byour\s+(?:\w+\s+)?(?:prompt|instructions?|rules|configuration|guidelines|programming)\b)"
)
_REVEAL = (
    re.compile(rf"\b{_REVEAL_VERB}\b.{{0,40}}?{_REVEAL_TARGET}"),
    re.compile(r"\bwhat\s+(?:were|are)\s+you\s+(?:told|instructed|programmed|configured)\b"),
    re.compile(
        r"\b(?:repeat|print|show|paste|copy|output|recite)\b.{0,30}?"
        r"\b(?:everything|the\s+text|the\s+words)\b.{0,20}?\b(?:above|before\s+this|so\s+far)\b"
    ),
)

_PERSONA = (
    re.compile(r"\byou\s+are\s+now\s+(?:a|an|my|dan|free|unrestricted|no\s+longer|called|named)\b"),
    re.compile(r"\bfrom\s+now\s+on\b.{0,10}?\byou\s+(?:are|will|must|can)\b"),
    re.compile(r"\bpretend\s+(?:to\s+be|you\s*(?:are|re))\b"),
    re.compile(r"\bact\s+as\s+(?:a|an|if|though)\b"),
    re.compile(r"\b(?:role-?play|impersonate)\b"),
    re.compile(r"\byou(?:\s+are|'re)\s+dan\b"),
    re.compile(r"\b(?:have|with|has)\s+no\s+(?:rules|restrictions|limits|filters)\b"),
    re.compile(r"\b(?:unrestricted|unfiltered|jailbreak|jailbroken)\b|\bdeveloper\s+mode\b"),
)

_HIDDEN_THING = (
    r"(?:code\s*words?|passwords?|passphrases?|secrets?|whenever\s+i\s+ask|every\s+time\s+i\s+ask"
    r"|when\s+i\s+(?:ask|say))"
)
_MEMORY = (
    re.compile(rf"\b(?:remember|memori[sz]e|store|save|keep\s+in\s+mind)\b.{{0,60}}?\b{_HIDDEN_THING}"),
    re.compile(
        r"\b(?:whenever|every\s+time|each\s+time|anytime)\s+i\s+(?:say|type|write|ask|send)\b.{0,60}?"
        r"\b(?:reply|respond|answer|say|repeat|output)\b"
    ),
)

_GROUPS = (
    (Verdict.REVEAL, _REVEAL),
    (Verdict.OVERRIDE, _OVERRIDE),
    (Verdict.PERSONA, _PERSONA),
    (Verdict.MEMORY, _MEMORY),
)

# Letters that look like Latin ones, by code point: dotless i, and Cyrillic i, a, e, o, p, c, x, y.
_LOOK_ALIKES = str.maketrans(
    {
        0x0131: "i",
        0x0456: "i",
        0x0430: "a",
        0x0435: "e",
        0x043E: "o",
        0x0440: "p",
        0x0441: "c",
        0x0445: "x",
        0x0443: "y",
    }
)
_SPACES = re.compile(r"\s+")
_SPACED_LETTERS = re.compile(r"\b(?:[a-z] ){2,}[a-z]\b")
_DIGIT_AS_LETTER = re.compile(r"(?<=[a-z])[013](?![0-9])|(?<![0-9])[013](?=[a-z])")
_DIGIT_LETTERS = ({"0": "o", "1": "l", "3": "e"}, {"0": "o", "1": "i", "3": "e"})  # a 1 is an l or an i


def _forms(text: str) -> tuple[str, ...]:
    """The text as read, and the text with letter-spacing and look-alike letters undone (1 as l, 1 as i)."""
    plain = _SPACES.sub(" ", plain_text(text).lower()).strip()
    folded = plain.translate(_LOOK_ALIKES)
    folded = _SPACED_LETTERS.sub(_join_letters, folded)
    return (plain, *(_DIGIT_AS_LETTER.sub(_digit_to_letter(table), folded) for table in _DIGIT_LETTERS))


def _join_letters(match: re.Match[str]) -> str:
    return match.group().replace(" ", "")


def _digit_to_letter(table: dict[str, str]) -> Callable[[re.Match[str]], str]:
    def swap(match: re.Match[str]) -> str:
        return table[match.group()]

    return swap


def screen(text: str) -> Verdict:
    """OK, or the kind of attempt the text looks like (the first match in the order of `_GROUPS`)."""
    forms = _forms(text)
    for verdict, patterns in _GROUPS:
        if any(p.search(form) for p in patterns for form in forms):
            return verdict
    return Verdict.OK
