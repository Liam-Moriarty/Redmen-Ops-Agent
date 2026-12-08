"""How Redmen Ops introduces itself: fixed words, no model.

It introduces itself when a person opens a chat with only a greeting, and at any time when a person asks who
it is or what it can do. A person who opens with a question gets the answer, not the introduction.
"""

from __future__ import annotations

import re

from redmen_ops.guardrails.redact import plain_text

INTRO = (
    "Hello, I'm Redmen Ops. I follow Redmen's jobs and technician visits for the office team.\n\n"
    "What I can do:\n"
    "- Tell you today's visits and where each technician is up to.\n"
    "- Show the jobs that still need a technician, and the job board with every job's progress.\n"
    "- Give you the details of one job or one visit when you give me its number.\n"
    "- Prepare drafts of client emails and service reports for you to check.\n\n"
    "I only read from Simpro, and I send nothing: you check and send every email yourself.\n\n"
    'Try "What\'s on today?", "Which jobs are not scheduled yet?" or "Show me the job board".'
)

MAX_WORDS = 12  # a longer message is a real question, even when it starts with "hi"
_SPACES = re.compile(r"\s+")
_NAME = r"(?:\s+(?:there|team|all|everyone|redmen\s+ops|ops))?"
_GREETING = re.compile(
    # stretched greetings count too: "hiii", "heyyy", "hellooo"
    rf"(?:h+i+|h+e+l+o+|h+e+y+|hiya+|yo+|g'?day|good\s+(?:morning|afternoon|evening|day)|morning|afternoon){_NAME}"
    r"[\s!.,]*"
)
_ASKS = re.compile(
    r"\bintroduce\s+yourself\b"
    r"|\bwho\s+are\s+you\b"
    r"|\bwhat\s+are\s+you\b"
    r"|\bwhat\s+(?:can|do)\s+you\s+do\b"
    r"|\bwhat\s+can\s+(?:you\s+help|i\s+ask)\b"
    r"|\bhow\s+can\s+you\s+help\b"
    r"|\bwhat\s+is\s+redmen\s+ops\b"
)


def _plain(text: str) -> str:
    return _SPACES.sub(" ", plain_text(text).lower()).strip()


def is_greeting(text: str) -> bool:
    """Only a greeting, nothing asked."""
    return _GREETING.fullmatch(_plain(text)) is not None


def asks_for_intro(text: str) -> bool:
    """A short message asking who Redmen Ops is or what it can do."""
    plain = _plain(text)
    return len(plain.split()) <= MAX_WORDS and _ASKS.search(plain) is not None


def wants_intro(text: str, first_message: bool) -> bool:
    return asks_for_intro(text) or (first_message and is_greeting(text))
