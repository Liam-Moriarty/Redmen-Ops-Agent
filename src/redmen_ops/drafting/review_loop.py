"""The only place where a language model touches a draft.

Two jobs: check and revise a notice or a report draft (`review`), and write the two wording fields
of a report (`write_report_wording`). The design rule is the same for both:

- the model has no tool that reads or writes anything (the checker and the writer have none; the
  reviser has only `exit_loop`, which ends a loop and touches nothing);
- it sees no earlier conversation (`include_contents="none"`, a fresh session for every call);
- every piece of outside text reaches it marked as a record, in the order `clean_text`, `redact`,
  then `wrap` last;
- a fixed checklist (plain code) always overrides the model: a PASS never rescues a failing draft,
  and a revision that breaks the checklist is thrown away.

`review()` drives the checker and the reviser step by step in plain code, so the checklist is in
charge and each step can be tested with a fake runner. `build_review_agent()` returns the ADK
`LoopAgent` built from the same two agents; it is the declared shape of that pair (and what the
structure tests inspect), not what runs the rounds.
"""

from __future__ import annotations

import asyncio
import json
import re
import uuid
import warnings
from collections.abc import Callable
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any, Protocol

from google.adk.agents import LlmAgent, LoopAgent
from google.adk.tools import exit_loop  # type: ignore[attr-defined]
from google.genai import types
from pydantic import BaseModel, ValidationError
from redadair_hub_agent import gemini, run_adk

from redmen_ops.drafting.report_builder import NO_NOTE, NOTHING_FURTHER, ReportWording
from redmen_ops.guardrails.redact import redact
from redmen_ops.guardrails.untrusted import clean_text, plain_characters, wrap
from redmen_ops.settings import get_settings

MAX_ROUNDS = 3
CALL_TIMEOUT = 45.0
STAFF_NOTE_MAX_CHARS = 600
APP_NAME = "redmen-ops-review"
PROMPTS_DIR = Path(__file__).resolve().parent.parent / "prompts"

_PROMPT_NAME = re.compile(r"^[a-z_]+\.v\d+\.md$")
_FENCE = re.compile(r"^```[A-Za-z]*[ \t]*\n(.*?)\n?```[ \t]*$", re.DOTALL)
_NOTICE_KINDS = frozenset({"visit_notice", "on_the_way", "visit_moved", "no_longer_on_the_way"})


class ModelUnavailable(Exception):
    """The model did not give a usable answer. The caller decides what to do."""


@dataclass(frozen=True)
class ReviewOutcome:
    text: str
    passed: bool
    rounds: int
    problems: list[str]


class AdkRunner(Protocol):
    async def __call__(
        self, agent: Any, text: str, *, app_name: str, user_id: str = "hub", session_id: str = ""
    ) -> str: ...


class _WordingOut(BaseModel):
    """The writer's output schema. `ReportWording` cleans and caps, so it is applied in code."""

    work_completed: str
    still_to_do: str


@cache
def load_prompt(name: str) -> str:
    if not _PROMPT_NAME.fullmatch(name):
        raise ValueError("A prompt name looks like notice_checker.v1.md.")
    return (PROMPTS_DIR / name).read_text(encoding="utf-8")


def _model() -> Any:
    settings = get_settings()
    return settings.model if settings.gemini == "off" else gemini(settings.model)


def _config() -> types.GenerateContentConfig:
    return types.GenerateContentConfig(
        thinking_config=types.ThinkingConfig(thinking_level=types.ThinkingLevel.LOW),
        temperature=0.2,
    )


def _instruction(prompt_name: str) -> Callable[[Any], str]:
    """A function, not a string: ADK then never reads braces in the prompt as state."""

    def instruction(_context: Any) -> str:
        return load_prompt(prompt_name)

    return instruction


def _agent(name: str, prompt: str, description: str, tools: list[Any], **extra: Any) -> LlmAgent:
    return LlmAgent(
        name=name,
        description=description,
        model=_model(),
        instruction=_instruction(prompt),
        tools=tools,
        include_contents="none",
        disallow_transfer_to_parent=True,
        disallow_transfer_to_peers=True,
        generate_content_config=_config(),
        **extra,
    )


def _prefix(kind: str) -> str:
    if kind in _NOTICE_KINDS:
        return "notice"
    if kind == "service_report":
        return "report"
    raise ValueError("Unknown draft kind.")


@cache
def _pair(prefix: str) -> tuple[LlmAgent, LlmAgent]:
    checker = _agent(
        f"{prefix}_checker",
        f"{prefix}_checker.v1.md",
        "Reads a draft and answers PASS or FIX with the problems.",
        [],
    )
    reviser = _agent(
        f"{prefix}_reviser",
        f"{prefix}_reviser.v1.md",
        "Rewrites a draft to fix the problems.",
        [exit_loop],
    )
    return checker, reviser


@cache
def _loop(prefix: str) -> LoopAgent:
    checker, reviser = _pair(prefix)
    with warnings.catch_warnings():
        # ADK 2.11 (pinned) marks LoopAgent deprecated; the pair's declared shape is still wanted.
        warnings.simplefilter("ignore", DeprecationWarning)
        return LoopAgent(
            name=f"{prefix}_review",
            description="Check, then revise, at most three rounds.",
            sub_agents=[checker, reviser],
            max_iterations=MAX_ROUNDS,
        )


def build_review_agent(kind: str) -> LoopAgent:
    """The declared shape of the checker and reviser pair that `review` drives."""
    return _loop(_prefix(kind))


@cache
def _writer() -> LlmAgent:
    return _agent(
        "report_writer",
        "report_writer.v1.md",
        "Writes the two wording fields of a service report from a work note.",
        [],
        output_schema=_WordingOut,
    )


def build_report_writer() -> LlmAgent:
    return _writer()


async def _run(runner: AdkRunner, agent: LlmAgent, text: str) -> str:
    """One model call: a fresh session, a time limit, and a plain error when anything goes wrong."""
    try:
        reply = await asyncio.wait_for(
            runner(agent, text, app_name=APP_NAME, user_id="hub", session_id=uuid.uuid4().hex),
            timeout=CALL_TIMEOUT,
        )
    except TimeoutError:
        raise ModelUnavailable("The model took too long to answer.") from None
    except Exception:
        raise ModelUnavailable("The model could not be reached.") from None
    if not isinstance(reply, str) or not reply.strip():
        raise ModelUnavailable("The model gave an empty answer.")
    return reply


def _plain(reply: str) -> str:
    """A revision as text: code fences off, hidden characters off, line breaks kept."""
    text = reply.strip()
    fenced = _FENCE.match(text)
    if fenced:
        text = fenced.group(1)
    return plain_characters(text, keep_newlines=True).strip()


def _message(kind: str, draft: str, facts: dict[str, str], problems: list[str], *extra: str) -> str:
    fact_lines = "\n".join(f"{k}: {v}" for k, v in facts.items())
    parts = [
        f"Kind: {kind}",
        wrap("DRAFT", redact(draft)),
        wrap("FACTS", redact(fact_lines)),
        wrap("CHECKLIST PROBLEMS", redact("\n".join(problems)) if problems else "none"),
        *extra,
    ]
    return "\n\n".join(parts)


def _staff_note_block(staff_note: str) -> str:
    return wrap("STAFF NOTE", redact(clean_text(staff_note, max_chars=STAFF_NOTE_MAX_CHARS)))


def _says_pass(verdict: str) -> bool:
    lines = verdict.strip().splitlines()
    return bool(lines) and lines[0].strip().upper().startswith("PASS")


async def review(
    kind: str,
    draft: str,
    facts: dict[str, str],
    checklist: Callable[[str], list[str]],
    staff_note: str = "",
    runner: AdkRunner = run_adk,
) -> ReviewOutcome:
    """Check and revise a draft for at most MAX_ROUNDS rounds. The checklist decides; the model only suggests.

    Raises ModelUnavailable when the model fails; the caller decides what staff are told.
    """
    checker, reviser = _pair(_prefix(kind))
    note_pending = bool(staff_note.strip())
    text = draft
    best = draft if not checklist(draft) else None  # the last text that passed the checklist
    for round_number in range(1, MAX_ROUNDS + 1):
        problems = checklist(text)
        verdict = ""
        if not (note_pending and round_number == 1):
            verdict = await _run(runner, checker, _message(kind, text, facts, problems))
        if not problems and _says_pass(verdict) and not note_pending:
            return ReviewOutcome(text, True, round_number, [])
        extra = [wrap("CHECKER NOTES", redact(verdict) if verdict else "none")]
        if note_pending:
            extra.append(_staff_note_block(staff_note))
        reply = await _run(runner, reviser, _message(kind, text, facts, problems, *extra))
        revised = _plain(reply)
        if revised and not checklist(revised):
            best = text = revised
            note_pending = False
    final = best if best is not None else text
    remaining = checklist(final)
    return ReviewOutcome(final, not remaining, MAX_ROUNDS, remaining)


def _parse_wording(reply: str) -> ReportWording:
    text = reply.strip()
    fenced = _FENCE.match(text)
    if fenced:
        text = fenced.group(1)
    try:
        data = _WordingOut.model_validate(json.loads(text))
        return ReportWording(work_completed=data.work_completed, still_to_do=data.still_to_do)
    except (ValueError, ValidationError):
        raise ModelUnavailable("The model's answer could not be read.") from None


async def write_report_wording(work_note: str, runner: AdkRunner = run_adk) -> ReportWording:
    """The two wording fields for a report. `work_note` is plain text, already cleaned and redacted."""
    if not work_note.strip():
        return ReportWording(work_completed=NO_NOTE, still_to_do=NOTHING_FURTHER)
    reply = await _run(runner, build_report_writer(), wrap("WORK NOTE", work_note))
    return _parse_wording(reply)
