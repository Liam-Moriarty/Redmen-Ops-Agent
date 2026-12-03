"""Redmen Ops, the one chat agent office staff talk to.

It answers from five read-only tools and can ask a crew to draft something; it can send nothing and write
nothing. In front of the model the message is screened; a tool off the list is blocked; the model's answer is
checked before a person sees it (see `redmen_ops.guardrails.callbacks`).
"""

from __future__ import annotations

from typing import Any

from google.adk.agents import LlmAgent
from google.genai import types
from redadair_hub_agent import gemini, turn_context_callback

from redmen_ops.captain.tools import READ_TOOLS
from redmen_ops.clock import SYDNEY
from redmen_ops.deps import get_deps
from redmen_ops.drafting.notice_templates import format_day
from redmen_ops.drafting.review_loop import load_prompt
from redmen_ops.guardrails.callbacks import (
    CANARY_LINE,
    PROMPT_NAME,
    guard_answer,
    guard_tool_call,
    screen_person_text,
)
from redmen_ops.settings import get_settings

DESCRIPTION = "Answers staff questions about site visits and drafts, and asks a crew to prepare a draft."


def instruction(readonly_context: Any) -> str:
    """The prompt, today's date in Sydney, then the canary line. A function, so braces are never state."""
    today = get_deps().clock.now().astimezone(SYDNEY).date()
    return f"{load_prompt(PROMPT_NAME)}\nToday is {format_day(today)}.\n{CANARY_LINE}"


def _model() -> Any:
    settings = get_settings()
    return settings.model if settings.gemini == "off" else gemini(settings.model)


def build_captain() -> LlmAgent:
    return LlmAgent(
        name="redmen_ops",
        description=DESCRIPTION,
        model=_model(),
        instruction=instruction,
        tools=list(READ_TOOLS),
        generate_content_config=types.GenerateContentConfig(
            thinking_config=types.ThinkingConfig(thinking_level=types.ThinkingLevel.LOW),
            temperature=0.2,
        ),
        before_model_callback=[screen_person_text, turn_context_callback],
        before_tool_callback=guard_tool_call,
        after_model_callback=guard_answer,
    )
