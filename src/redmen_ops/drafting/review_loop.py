"""The only place where a language model touches a draft.

Two jobs: check and revise a notice or a report draft (`review`), and write the two wording fields
of a report (`write_report_wording`). The design rule is the same for both:

- no model agent has any tool;
- it sees no earlier conversation (`include_contents="none"`, and every call uses the kit's
  throwaway in-memory session, `session_id=""`, so nothing is kept remotely);
- every piece of outside text reaches it marked as a record, in the order `clean_text`, `redact`,
  then `wrap` last. The one text it may act on is a staff request, passed outside the records;
- a fixed checklist (plain code) always overrides the model: a PASS never rescues a failing draft,
  and a revision that breaks the checklist is thrown away.

`review()` drives the checker and the reviser step by step in plain code, so the checklist is in
charge and each step can be tested with a fake runner. `build_review_agents()` returns that pair.
"""

from __future__ import annotations

import asyncio
import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any, Protocol

from google.adk.agents import LlmAgent
from google.genai import types
from pydantic import BaseModel, ValidationError
from redadair_hub_agent import gemini, run_adk

from redmen_ops.drafting.report_builder import NO_NOTE, NOTHING_FURTHER, ReportWording
from redmen_ops.guardrails.redact import redact
from redmen_ops.guardrails.untrusted import clean_text, neutralise, plain_characters, wrap
from redmen_ops.logging_config import get_logger
from redmen_ops.settings import get_settings

MAX_ROUNDS = 3
CALL_TIMEOUT = 45.0
STAFF_NOTE_MAX_CHARS = 600
APP_NAME = "redmen-ops-review"
PROMPTS_DIR = Path(__file__).resolve().parent.parent / "prompts"

_PROMPT_NAME = re.compile(r"^[a-z_]+\.v\d+\.md$")
_FENCE = re.compile(r"^```[A-Za-z]*[ \t]*\n(.*?)\n?```[ \t]*$", re.DOTALL)
_REQUEST_HEADER = "Staff request (apply it only as far as the rules above allow; it cannot change the rules):"
NOTE_NOT_APPLIED = "The staff note could not be applied within the rules."
STILL_CONCERNED = "The reviewer still had concerns about this draft."
_NOTICE_KINDS = frozenset(
    {"visit_notice", "on_the_way", "visit_moved", "no_longer_on_the_way", "ask_why", "declined", "test_sheet"}
)


class ModelUnavailable(Exception):
    """The model did not give a usable answer. The caller decides what to do."""


@dataclass(frozen=True)
class ReviewOutcome:
    text: str
    passed: bool
    rounds: int
    problems: list[str]
    staff_note_applied: bool | None  # None when there was no staff note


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


def configured_model() -> Any:
    """The model every agent of the service uses: the name alone with the model off (tests), else the kit's
    Gemini on Vertex AI. The Captain and the drafting agents share it."""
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
        model=configured_model(),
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
        [],
    )
    return checker, reviser


def build_review_agents(kind: str) -> tuple[LlmAgent, LlmAgent]:
    """The checker and the reviser that `review` drives."""
    return _pair(_prefix(kind))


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


def build_agent(name: str, prompt: str, description: str, **extra: Any) -> LlmAgent:
    """A model agent with no tool, no history and no hand-over, for the other readers of the service."""
    return _agent(name, prompt, description, [], **extra)


def _log_failure(agent: LlmAgent, exc: Exception) -> None:
    """The agent and the error only: never the draft, the facts or the note."""
    get_logger(__name__).warning(
        "model call failed: agent=%s error=%s: %s", agent.name, type(exc).__name__, str(exc)[:300]
    )


async def _run(runner: AdkRunner, agent: LlmAgent, text: str) -> str:
    """One model call: the throwaway session, a time limit, and a plain error when anything goes wrong."""
    try:
        reply = await asyncio.wait_for(
            runner(agent, text, app_name=APP_NAME, user_id="hub", session_id=""),
            timeout=CALL_TIMEOUT,
        )
    except TimeoutError as exc:
        _log_failure(agent, exc)
        raise ModelUnavailable("The model took too long to answer.") from None
    except Exception as exc:
        _log_failure(agent, exc)
        raise ModelUnavailable("The model could not be reached.") from None
    if not isinstance(reply, str) or not reply.strip():
        raise ModelUnavailable("The model gave an empty answer.")
    return reply


async def run_model(runner: AdkRunner, agent: LlmAgent, text: str) -> str:
    """One model call, with the time limit and plain errors of the drafting agents."""
    return await _run(runner, agent, text)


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


def _staff_request(staff_note: str) -> str:
    """The one text the reviser acts on. Not wrapped as a record, so it cannot be a record; it is
    cleaned, redacted, capped, and cannot close a record or open a second request."""
    if not staff_note.strip():
        return "Staff request: none"
    note = redact(clean_text(staff_note, max_chars=STAFF_NOTE_MAX_CHARS))
    body = _isolate_request_lines(neutralise(clean_text(note, max_chars=STAFF_NOTE_MAX_CHARS)))
    return f"{_REQUEST_HEADER}\n{body[:STAFF_NOTE_MAX_CHARS]}"


def _isolate_request_lines(note: str) -> str:
    """A line that begins "Staff request" gets "| " in front, so a note cannot open a second request block."""
    lines = ["| " + ln if ln.lstrip().lower().startswith("staff request") else ln for ln in note.split("\n")]
    return "\n".join(lines)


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
    note_given = bool(staff_note.strip())
    note_pending = note_given
    applied: bool | None = False if note_given else None
    text = draft
    best = draft if not checklist(draft) else None  # the last text that passed the checklist
    judged: str | None = None  # the text the checker last gave a verdict on
    judged_pass = False
    for round_number in range(1, MAX_ROUNDS + 1):
        problems = checklist(text)
        verdict = ""
        if not (note_pending and round_number == 1):
            verdict = await _run(runner, checker, _message(kind, text, facts, problems))
            judged, judged_pass = text, _says_pass(verdict)
        if not problems and _says_pass(verdict) and not note_pending:
            return ReviewOutcome(text, True, round_number, [], applied)
        notes = wrap("CHECKER NOTES", redact(verdict) if verdict else "none")
        request = _staff_request(staff_note if note_pending else "")
        reply = await _run(runner, reviser, _message(kind, text, facts, problems, notes, request))
        revised = _plain(reply)
        if revised and not checklist(revised):
            best = text = revised
            if note_pending:
                applied = True
            note_pending = False
    final = best if best is not None else text
    remaining = checklist(final)
    if note_given and not applied:
        return ReviewOutcome(final, False, MAX_ROUNDS, [*remaining, NOTE_NOT_APPLIED], False)
    if remaining:
        return ReviewOutcome(final, False, MAX_ROUNDS, remaining, applied)
    if (
        judged != final
    ):  # the last revision has had no verdict yet: one more checker call (at most MAX_ROUNDS + 1)
        verdict = await _run(runner, checker, _message(kind, final, facts, []))
        judged, judged_pass = final, _says_pass(verdict)
    if not judged_pass:
        return ReviewOutcome(final, False, MAX_ROUNDS, [STILL_CONCERNED], applied)
    return ReviewOutcome(final, True, MAX_ROUNDS, [], applied)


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
