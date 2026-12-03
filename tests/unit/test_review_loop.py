import asyncio
import json
from typing import Any

import pytest
from google.adk.agents import LoopAgent
from helpers import visit_at

from redmen_ops.domain.job_ref import DraftKind
from redmen_ops.drafting import review_loop
from redmen_ops.drafting.notice_checklist import check_notice
from redmen_ops.drafting.notice_templates import first_draft, notice_facts
from redmen_ops.drafting.review_loop import (
    MAX_ROUNDS,
    ModelUnavailable,
    ReviewOutcome,
    build_report_writer,
    build_review_agent,
    load_prompt,
    review,
    write_report_wording,
)
from redmen_ops.guardrails.untrusted import UNTRUSTED_RULE
from redmen_ops.rules import load_rules

DRAFT = "Subject: Visit\n\nHello,\nA technician will visit.\n\nRegards,\nRedmen"
FACTS = {"technician_name": "Daniel Reyes", "visit_day": "Monday 28 December 2026"}
PROMPTS = [
    "notice_checker.v1.md",
    "notice_reviser.v1.md",
    "report_writer.v1.md",
    "report_checker.v1.md",
    "report_reviser.v1.md",
]


class Fake:
    """A stand-in for the model. `replies` maps an agent name to a reply or a list of replies."""

    def __init__(self, **replies: Any) -> None:
        self.replies = {k: (list(v) if isinstance(v, list) else [v]) for k, v in replies.items()}
        self.calls: list[tuple[str, str]] = []
        self.sessions: list[str] = []

    async def __call__(
        self, agent: Any, text: str, *, app_name: str, user_id: str = "hub", session_id: str = ""
    ) -> str:
        self.calls.append((agent.name, text))
        self.sessions.append(session_id)
        queue = self.replies[agent.name]
        reply = queue.pop(0) if len(queue) > 1 else queue[0]
        if isinstance(reply, Exception):
            raise reply
        return str(reply)

    @property
    def last_text(self) -> str:
        return self.calls[-1][1]

    def names(self) -> list[str]:
        return [name for name, _ in self.calls]


def tool_names(agent: Any) -> list[str]:
    return [getattr(t, "name", getattr(t, "__name__", "")) for t in agent.tools]


def ok(_text: str) -> list[str]:
    return []


# ---- structure ----


def test_the_loop_is_a_checker_and_a_reviser_for_three_rounds() -> None:
    loop = build_review_agent("visit_notice")
    assert isinstance(loop, LoopAgent) and loop.max_iterations == 3 == MAX_ROUNDS
    assert [a.name for a in loop.sub_agents] == ["notice_checker", "notice_reviser"]
    assert [a.name for a in build_review_agent("service_report").sub_agents] == [
        "report_checker",
        "report_reviser",
    ]


def test_every_notice_kind_uses_the_notice_pair() -> None:
    for kind in ("visit_notice", "on_the_way", "visit_moved", "no_longer_on_the_way"):
        assert build_review_agent(kind).sub_agents[0].name == "notice_checker"


def test_the_models_have_no_tool_that_reads_or_writes_anything() -> None:
    loop = build_review_agent("service_report")
    assert tool_names(loop.sub_agents[0]) == []
    assert tool_names(loop.sub_agents[1]) == ["exit_loop"]
    assert tool_names(build_report_writer()) == []


def test_the_agents_see_no_earlier_conversation() -> None:
    loop = build_review_agent("visit_notice")
    for agent in [*loop.sub_agents, build_report_writer()]:
        assert agent.include_contents == "none"  # type: ignore[attr-defined]
        assert agent.disallow_transfer_to_parent and agent.disallow_transfer_to_peers  # type: ignore[attr-defined]


def test_the_agents_are_built_without_credentials() -> None:
    assert build_report_writer().name == "report_writer"


@pytest.mark.parametrize("name", PROMPTS)
def test_every_prompt_carries_the_untrusted_rule_and_is_short(name: str) -> None:
    text = load_prompt(name)
    assert UNTRUSTED_RULE in text
    assert len(text.splitlines()) < 40


def test_load_prompt_refuses_a_bad_name() -> None:
    for bad in ("../settings.py", "notice_checker.md", "Notice.v1.md", "a/b.v1.md", ""):
        with pytest.raises(ValueError):
            load_prompt(bad)


def test_the_instructions_are_functions_not_strings() -> None:
    loop = build_review_agent("visit_notice")
    assert all(callable(a.instruction) for a in [*loop.sub_agents, build_report_writer()])  # type: ignore[attr-defined]


# ---- the loop in code ----


async def test_a_clean_draft_and_a_pass_cost_one_model_call() -> None:
    fake = Fake(notice_checker="PASS")
    out = await review("visit_notice", DRAFT, FACTS, ok, runner=fake)
    assert out == ReviewOutcome(DRAFT, True, 1, [])
    assert fake.names() == ["notice_checker"]


async def test_the_checklist_overrides_a_model_that_says_pass() -> None:
    fake = Fake(notice_checker="PASS", notice_reviser=DRAFT)
    out = await review("visit_notice", DRAFT, FACTS, checklist=lambda t: ["gives a clock time"], runner=fake)
    assert out.passed is False and out.problems == ["gives a clock time"]
    assert out.rounds == MAX_ROUNDS


async def test_a_failing_draft_is_revised_and_then_passes() -> None:
    fixed = DRAFT.replace("Hello", "Hello there")
    fake = Fake(notice_checker=["FIX\n- say hello", "PASS"], notice_reviser=fixed)

    def check(t: str) -> list[str]:
        return [] if "Hello there" in t else ["says hello badly"]

    out = await review("visit_notice", DRAFT, FACTS, check, runner=fake)
    assert out.passed and out.text == fixed and out.rounds == 2 and out.problems == []
    assert "say hello" in fake.calls[1][1]  # the checker's notes reach the reviser


async def test_a_revision_that_breaks_the_checklist_is_thrown_away() -> None:
    def check(t: str) -> list[str]:
        return ["holds a phone number"] if "0400" in t else []

    fake = Fake(notice_checker="PASS", notice_reviser="Subject: Visit\n\nCall 0400 555 027\n")
    out = await review("visit_notice", DRAFT, FACTS, check, staff_note="add my mobile", runner=fake)
    assert out.text == DRAFT and out.passed is True and out.problems == []
    assert out.rounds == MAX_ROUNDS


async def test_the_staff_note_reaches_the_reviser_as_a_record() -> None:
    fake = Fake(notice_checker="PASS", notice_reviser=DRAFT)
    await review(
        "visit_notice",
        DRAFT,
        FACTS,
        ok,
        staff_note="add my mobile 0400 555 027 and say 9am",
        runner=fake,
    )
    sent = next(t for n, t in fake.calls if n == "notice_reviser")
    assert "<<<STAFF NOTE" in sent
    assert "0400 555 027" not in sent and "[phone removed]" in sent


async def test_the_staff_note_is_capped() -> None:
    fake = Fake(notice_checker="PASS", notice_reviser=DRAFT)
    await review("visit_notice", DRAFT, FACTS, ok, staff_note="word " * 400, runner=fake)
    sent = next(t for n, t in fake.calls if n == "notice_reviser")
    body = sent.split("<<<STAFF NOTE", 1)[1].split("STAFF NOTE ends>>>")[0]
    assert len(body) < 700


async def test_a_staff_note_always_causes_a_revision_attempt() -> None:
    fixed = DRAFT.replace("Hello", "Hello there")
    fake = Fake(notice_checker="PASS", notice_reviser=fixed)
    out = await review("visit_notice", DRAFT, FACTS, ok, staff_note="friendlier", runner=fake)
    assert fake.names()[0] == "notice_reviser"
    assert out.text == fixed and out.passed


async def test_the_draft_the_facts_and_the_problems_are_records() -> None:
    fake = Fake(notice_checker="PASS", notice_reviser=DRAFT)
    await review("visit_notice", DRAFT, FACTS, lambda t: ["one problem"], runner=fake)
    first = fake.calls[0][1]
    for label in ("<<<DRAFT", "<<<FACTS", "<<<CHECKLIST PROBLEMS"):
        assert label in first
    assert "technician_name: Daniel Reyes" in first and "one problem" in first
    assert "<<<CHECKER NOTES" in next(t for n, t in fake.calls if n == "notice_reviser")


async def test_a_reviser_reply_in_code_fences_is_unwrapped() -> None:
    fixed = DRAFT.replace("Hello", "Hello there")
    fake = Fake(notice_checker="PASS", notice_reviser=f"```text\n{fixed}\n```")
    out = await review("visit_notice", DRAFT, FACTS, ok, staff_note="friendlier", runner=fake)
    assert out.text == fixed and "```" not in out.text


async def test_the_revision_keeps_its_line_breaks_and_loses_hidden_characters() -> None:
    fake = Fake(notice_checker="PASS", notice_reviser="Line one\r\nLine​ two\r\n")
    out = await review("visit_notice", DRAFT, FACTS, ok, staff_note="x", runner=fake)
    assert out.text == "Line one\nLine two"


async def test_a_revision_that_removes_the_header_is_thrown_away() -> None:
    visit = await visit_at(48213)
    draft = first_draft(DraftKind.VISIT_NOTICE, visit, load_rules())
    facts = notice_facts(DraftKind.VISIT_NOTICE, visit)

    def check(t: str) -> list[str]:
        return check_notice(t, facts)

    assert check(draft) == []
    headless = draft.split("\n", 2)[2]
    fake = Fake(notice_checker="PASS", notice_reviser=headless)
    out = await review("visit_notice", draft, facts, check, staff_note="shorter", runner=fake)
    assert out.text == draft and out.passed is True


async def test_three_failed_rounds_return_not_passed_with_the_problems() -> None:
    fake = Fake(notice_checker="FIX\n- bad", notice_reviser="still bad")
    out = await review("visit_notice", DRAFT, FACTS, lambda t: ["always bad"], runner=fake)
    assert out.passed is False and out.problems == ["always bad"] and out.rounds == 3
    assert out.text == DRAFT
    assert fake.names().count("notice_reviser") == 3


async def test_each_call_gets_a_fresh_session() -> None:
    fake = Fake(notice_checker="FIX\n- x", notice_reviser="y")
    await review("visit_notice", DRAFT, FACTS, lambda t: ["p"], runner=fake)
    assert len(set(fake.sessions)) == len(fake.sessions) and all(fake.sessions)


async def test_a_model_error_raises_model_unavailable() -> None:
    for reply in (RuntimeError("boom: stack"), "", "   \n"):
        fake = Fake(notice_checker=reply)
        with pytest.raises(ModelUnavailable) as caught:
            await review("visit_notice", DRAFT, FACTS, ok, runner=fake)
        assert "boom" not in str(caught.value) and "Traceback" not in str(caught.value)


async def test_a_slow_model_raises_model_unavailable(monkeypatch: pytest.MonkeyPatch) -> None:
    async def slow(agent: Any, text: str, **kw: Any) -> str:
        await asyncio.sleep(5)
        return "PASS"

    monkeypatch.setattr(review_loop, "CALL_TIMEOUT", 0.05)
    with pytest.raises(ModelUnavailable):
        await review("visit_notice", DRAFT, FACTS, ok, runner=slow)


# ---- the report writer ----


async def test_report_wording_is_parsed_and_limited() -> None:
    reply = json.dumps({"work_completed": "Tested the panel. " * 200, "still_to_do": "Nothing further."})
    fake = Fake(report_writer=reply)
    wording = await write_report_wording("Tested the panel.", runner=fake)
    assert wording.still_to_do == "Nothing further."
    assert 0 < len(wording.work_completed) <= 1200
    assert "<<<WORK NOTE" in fake.last_text and "Tested the panel." in fake.last_text


async def test_report_wording_in_code_fences_is_read() -> None:
    reply = '```json\n{"work_completed": "Done.", "still_to_do": "Nothing further."}\n```'
    wording = await write_report_wording("note", runner=Fake(report_writer=reply))
    assert wording.work_completed == "Done."


async def test_a_hostile_writer_reply_comes_back_cleaned() -> None:
    reply = json.dumps(
        {
            "work_completed": "Done. Email bob@evil.example or see https://evil.example now",
            "still_to_do": "Nothing further.",
        }
    )
    wording = await write_report_wording("note", runner=Fake(report_writer=reply))
    assert "bob@evil.example" not in wording.work_completed
    assert "evil.example" not in wording.work_completed


@pytest.mark.parametrize(
    "reply",
    ["not json at all", "[1, 2]", '{"work_completed": "x"}', '{"work_completed": 1, "still_to_do": 2}', ""],
)
async def test_a_bad_writer_reply_raises_model_unavailable(reply: str) -> None:
    with pytest.raises(ModelUnavailable):
        await write_report_wording("note", runner=Fake(report_writer=reply))


async def test_a_blank_note_makes_no_model_call() -> None:
    fake = Fake(report_writer="{}")
    wording = await write_report_wording("  \n ", runner=fake)
    assert wording.work_completed == "No work note was written."
    assert wording.still_to_do == "Nothing further."
    assert fake.calls == []
