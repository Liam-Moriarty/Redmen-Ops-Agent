"""Collect the cards a crew posts, outside the Hub. For local testing only.

This depends on the Hub kit's PRIVATE names (`_OUT`, `_Out`): the kit has no public way to open the collection
that the Hub opens for each message. A new kit copy may break it; `tests/contract` shows where.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from redadair_hub_agent import CrewJob, CrewResult
from redadair_hub_agent.app import _OUT, _Out


async def collect_cards(
    fn: Callable[[CrewJob], Awaitable[CrewResult]], job: CrewJob
) -> tuple[CrewResult, list[dict[str, Any]]]:
    """Run a crew function inside the kit's per-message collection and return its result and its cards."""
    out = _Out()
    token = _OUT.set(out)
    try:
        result = await fn(job)
    finally:
        _OUT.reset(token)
    return result, list(out.cards)
