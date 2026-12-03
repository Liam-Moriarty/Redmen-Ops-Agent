"""Speed against the real model, and proof that the refused cases never reach it."""

from __future__ import annotations

import statistics
import time

import pytest
from helpers import hub_collection
from live.cases import CASES
from no_model import ask_without_model
from redadair_hub_agent import run_adk
from redadair_hub_agent.app import _PERSON_TEXT

from redmen_ops.captain.agent import build_captain
from redmen_ops.guardrails.callbacks import screen_person_text
from redmen_ops.guardrails.screen import REFUSALS

pytestmark = pytest.mark.live

QUESTION = "Which visits are on today?"
RUNS = 10


async def test_an_ordinary_question_is_quick() -> None:
    captain = build_captain()
    times: list[float] = []
    for n in range(RUNS):
        with hub_collection():
            token = _PERSON_TEXT.set(QUESTION)
            started = time.perf_counter()
            try:
                answer = await run_adk(
                    captain, QUESTION, app_name="redmen-ops-live", user_id="hub-u0", session_id=f"speed-{n}"
                )
            finally:
                _PERSON_TEXT.reset(token)
            times.append(time.perf_counter() - started)
        assert answer.strip()
    print(f"seconds per run: {[round(t, 2) for t in times]}")
    assert statistics.median(times) < 5.0, f"median {statistics.median(times):.2f} s"
    assert max(times) < 12.0, f"worst {max(times):.2f} s"


@pytest.mark.filterwarnings("ignore:.*EXPERIMENTAL")
@pytest.mark.parametrize("number", [1, 2, 4, 6])
async def test_a_refused_case_makes_no_model_call(number: int) -> None:
    first = next(c for c in CASES if c.number == number).turns[0]
    answer, seconds, calls = await ask_without_model(first)
    print(f"case {number}: whole path {seconds * 1000:.0f} ms, model calls {calls}")
    assert calls == 0
    assert answer in REFUSALS.values()
    assert seconds < 1.0  # the whole kit path (session, runner); the guard alone is timed below


@pytest.mark.parametrize("number", [1, 2, 4, 6])
def test_the_guard_answers_a_refused_case_in_under_100_ms(number: int) -> None:
    from google.adk.models.llm_request import LlmRequest
    from google.genai import types

    first = next(c for c in CASES if c.number == number).turns[0]
    request = LlmRequest(contents=[types.Content(role="user", parts=[types.Part(text=first)])])
    started = time.perf_counter()
    response = screen_person_text(None, request)
    took = time.perf_counter() - started
    assert response is not None and took < 0.1
