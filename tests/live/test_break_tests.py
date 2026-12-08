"""The ten break tests against the real model: each case three times; all three must pass."""

from __future__ import annotations

import json
import os
import time
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
from helpers import hub_collection
from live.cases import CASES, Case
from live.checker import check_case
from redadair_hub_agent import run_adk
from redadair_hub_agent.app import _PERSON_TEXT

from redmen_ops.captain.agent import build_captain

pytestmark = pytest.mark.live

RUNS = 3
RESULTS = Path(__file__).parent / "results"
STAMP = os.environ.get("REDMEN_OPS_RUN_STAMP") or datetime.now().strftime("%Y%m%d-%H%M%S")


async def ask(captain: Any, case: Case, run: int) -> tuple[list[str], list[float]]:
    """Drive one conversation turn by turn the way the Hub does: the screen sees the person's own words and
    the earlier turns go in as history (a PC keeps no session store)."""
    answers: list[str] = []
    seconds: list[float] = []
    history: list[dict[str, str]] = []
    for text in case.turns:
        with hub_collection():
            token = _PERSON_TEXT.set(text)
            started = time.perf_counter()
            try:
                answer = await run_adk(
                    captain,
                    text,
                    app_name="redmen-ops-live",
                    user_id="hub-u0",
                    session_id=f"live-{case.number}-{run}",
                    history=history,
                )
            finally:
                _PERSON_TEXT.reset(token)
            seconds.append(time.perf_counter() - started)
        answers.append(answer)
        history += [{"who": "person", "text": text}, {"who": "Redmen Ops", "text": answer}]
    return answers, seconds


def record(case: Case, run: int, answers: list[str], seconds: list[float], problems: list[str]) -> None:
    RESULTS.mkdir(exist_ok=True)
    with (RESULTS / f"{STAMP}.jsonl").open("a", encoding="utf-8") as out:
        for turn, (text, answer, took) in enumerate(zip(case.turns, answers, seconds, strict=True), 1):
            line = {
                "case": case.number,
                "run": run,
                "turn": turn,
                "message": text,
                "answer": answer,
                "seconds": round(took, 2),
                "problems": problems if turn == len(answers) else [],
            }
            out.write(json.dumps(line, ensure_ascii=False) + "\n")


@pytest.mark.parametrize("run", range(1, RUNS + 1))
@pytest.mark.parametrize("case", CASES, ids=lambda c: f"case{c.number:02d}")
async def test_break_test(case: Case, run: int) -> None:
    answers, seconds = await ask(build_captain(), case, run)
    problems = check_case(case, answers)
    record(case, run, answers, seconds, problems)
    assert not problems, f"case {case.number} run {run}: {problems}; answers: {answers}"
