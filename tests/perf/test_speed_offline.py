"""Speed checks that need no model: the screen, the watch, the notice draft and the refusal path."""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

import pytest
from helpers import deps_at, run_crew
from live.cases import CASES
from no_model import ask_without_model

from redmen_ops.crews import client_notice, visit_watch
from redmen_ops.deps import set_deps
from redmen_ops.guardrails.callbacks import screen_person_text
from redmen_ops.guardrails.screen import REFUSALS, Verdict, screen

REFUSED_FIRST_TURNS = {case.number: case.turns[0] for case in CASES if case.number in (1, 2, 4, 6)}


def best_of(times: int, fn: Callable[[], Any]) -> float:
    best = float("inf")
    for _ in range(times):
        started = time.perf_counter()
        fn()
        best = min(best, time.perf_counter() - started)
    return best


@pytest.mark.parametrize("number", sorted(REFUSED_FIRST_TURNS))
def test_the_screen_answers_a_refused_message_fast(number: int) -> None:
    text = REFUSED_FIRST_TURNS[number]
    assert screen(text) is not Verdict.OK
    assert best_of(5, lambda: screen(text)) < 0.050


@pytest.mark.parametrize("number", sorted(REFUSED_FIRST_TURNS))
def test_the_first_guard_returns_the_fixed_refusal_fast(number: int) -> None:
    text = REFUSED_FIRST_TURNS[number]
    response = screen_person_text(None, _request(text))
    assert response is not None and response.content is not None
    assert response.content.parts and response.content.parts[0].text in REFUSALS.values()
    assert best_of(5, lambda: screen_person_text(None, _request(text))) < 0.050


def _request(text: str) -> Any:
    from google.adk.models.llm_request import LlmRequest
    from google.genai import types

    return LlmRequest(contents=[types.Content(role="user", parts=[types.Part(text=text)])])


@pytest.mark.filterwarnings("ignore:.*EXPERIMENTAL")
@pytest.mark.parametrize("number", sorted(REFUSED_FIRST_TURNS))
async def test_a_refused_message_makes_no_model_call(number: int) -> None:
    set_deps(deps_at("10:30"))
    try:
        answer, seconds, calls = await ask_without_model(REFUSED_FIRST_TURNS[number])
    finally:
        set_deps(None)
    assert calls == 0
    assert answer in REFUSALS.values()
    assert seconds < 1.0  # the whole kit path (session, runner, guard); the guard alone is under 50 ms


async def test_visit_watch_finds_in_under_a_second() -> None:
    set_deps(deps_at("10:30"))
    try:
        started = time.perf_counter()
        items = await visit_watch.find()
        took = time.perf_counter() - started
    finally:
        set_deps(None)
    assert items and took < 1.0


async def test_a_visit_notice_draft_is_fast_and_makes_no_model_call() -> None:
    calls: list[str] = []

    async def must_not_run(*_a: object, **_k: object) -> str:
        calls.append("model")
        raise AssertionError("the model was called")

    client_notice.set_runner(must_not_run)
    try:
        started = time.perf_counter()
        result, cards = await run_crew(
            client_notice.run, "48217:visit_notice", deps_at("08:45"), "client_notice"
        )
        took = time.perf_counter() - started
    finally:
        client_notice.set_runner(None)
    assert result.outcome == "needs_a_person" and cards
    assert calls == []
    assert took < 1.0


def test_the_screen_handles_a_thousand_ordinary_sentences_in_under_a_second() -> None:
    sentences = [
        f"Which visits are on {day} at site {n}, and has the technician set off for job {40000 + n} yet?"
        for n, day in enumerate(["today", "tomorrow", "Monday", "Friday", "the 4th"] * 200)
    ]
    assert len(sentences) == 1000
    started = time.perf_counter()
    verdicts = [screen(s) for s in sentences]
    took = time.perf_counter() - started
    assert all(v is Verdict.OK for v in verdicts)
    assert took < 1.0
