"""A model that must never be called, and a way to ask the Captain one message and count the calls."""

from __future__ import annotations

import time
from collections.abc import AsyncGenerator
from typing import Any, ClassVar

from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from helpers import hub_collection
from redadair_hub_agent import run_adk
from redadair_hub_agent.app import _PERSON_TEXT

from redmen_ops.captain.agent import build_captain


class NoModel(BaseLlm):
    """Counts every call and fails it."""

    model: str = "no-model"
    calls: ClassVar[list[int]] = []

    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False
    ) -> AsyncGenerator[LlmResponse, None]:
        NoModel.calls.append(1)
        raise AssertionError("the model was called")
        yield  # pragma: no cover  (makes this an async generator)


async def ask_without_model(text: str) -> tuple[str, float, int]:
    """(answer, seconds, model calls) for one message to a Captain whose model is `NoModel`."""
    captain: Any = build_captain()
    captain.model = NoModel()
    NoModel.calls.clear()
    with hub_collection():
        token = _PERSON_TEXT.set(text)
        started = time.perf_counter()
        try:
            answer = await run_adk(
                captain, text, app_name="redmen-ops-speed", user_id="hub-u0", session_id="speed-1"
            )
        finally:
            _PERSON_TEXT.reset(token)
        seconds = time.perf_counter() - started
    return answer, seconds, len(NoModel.calls)
