import asyncio
import base64
import json
import logging
from collections.abc import Iterator
from dataclasses import replace
from datetime import date
from typing import Any

import pytest
from helpers import assert_only_a_failure_card, deps_at, hub_collection, run_crew, run_decision
from redadair_hub_agent import Decision

from redmen_ops.crews import client_notice
from redmen_ops.deps import Deps, set_deps
from redmen_ops.drafting.common_rules import OLD_HEADER
from redmen_ops.drafting.notice_templates import format_day
from redmen_ops.drafting.review_loop import ModelUnavailable
from redmen_ops.guardrails.redact import contains_email, contains_phone
from redmen_ops.watch.events import detect_events
from redmen_ops.watch.notice_timing import NoticePlan, NoticeWhen


class FakeRunner:
    """A stand-in for the model: the checker passes, the reviser returns `revision(text)`."""

    def __init__(self, draft: str = "", revision: Any = None, error: Exception | None = None) -> None:
        self.draft = draft  # the text the reviser is given back, changed by `revision`
        self.revision = revision or (lambda t: t.replace("Hello ", "Hello dear ", 1))
        self.error = error
        self.calls: list[str] = []

    async def __call__(
        self, agent: Any, text: str, *, app_name: str, user_id: str = "hub", session_id: str = ""
    ) -> str:
        self.calls.append(agent.name)
        if self.error is not None:
            raise self.error
        if agent.name.endswith("checker"):
            return "PASS"
        return str(self.revision(self.draft))


def stored_text(deps: Deps, schedule_id: int, kind: str) -> str:
    draft = deps.ledger.latest_draft(schedule_id, kind)
    assert draft is not None
    return draft.text


@pytest.fixture(autouse=True)
def no_real_model() -> Iterator[None]:
    client_notice.set_runner(FakeRunner(error=AssertionError("a real model call was attempted")))
    yield
    client_notice.set_runner(None)


async def run(job: str, deps: Deps) -> tuple[Any, list[dict[str, Any]]]:
    return await run_crew(client_notice.run, job, deps, "client_notice")


def decision(job: str, name: str, value: str = "", note: str = "") -> Decision:
    sid, kind = job.split(":")[:2]
    return Decision(
        crew="client_notice",
        job=job,
        card=f"{kind}-{sid}",
        decision=name,
        value={"note": note} if note else {},
        who={"name": "Jane Doe"},
        approved=False,
    )


def facts_of(card: dict[str, Any]) -> dict[str, str]:
    return {f["label"]: f["value"] for f in card["facts"]}


def text_of(card: dict[str, Any]) -> str:
    return base64.b64decode(card["files"][0]["b64"]).decode()


async def draft_notice(deps: Deps, job: str = "48217:visit_notice") -> list[dict[str, Any]]:
    result, cards = await run(job, deps)
    assert result.outcome == "needs_a_person"
    return cards


# ---- find ----


async def test_find_maps_each_event_to_its_draft_reference() -> None:
    first = deps_at("07:00")
    await detect_events(first)
    set_deps(deps_at("10:30", ledger=first.ledger))
    items = await client_notice.find()
    set_deps(None)
    jobs = {i["job"] for i in items}
    # 48213 is today: nothing to tell; 48217 moved to 11 Jan: its notice is due now
    assert "48213:on_the_way" in jobs and "48213:visit_notice" not in jobs and "48213:call_ahead" not in jobs
    assert "48217:visit_notice" in jobs
    # nothing was drafted before, so there is no email to correct: these would end without a card
    assert "48217:visit_moved:2027-01-11" not in jobs and "48214:no_longer_on_the_way" not in jobs
    assert all(j.split(":")[1] in client_notice.KINDS for j in jobs)


# ---- run ----


async def test_assigned_gives_a_visit_notice_draft_with_no_model_call() -> None:
    result, cards = await run("48217:visit_notice", deps_at("08:45"))
    assert result.outcome == "needs_a_person" and result.fingerprint == "48217:visit_notice"
    assert result.why == "A visit notice is ready to check."
    assert cards[-1]["id"] == "visit_notice-48217"
    assert cards[-1]["files"][0]["name"] == "visit-notice-48217.txt"
    assert cards[-1]["icon"] == "approve"  # the fake runner raises if the model is touched


async def test_a_visit_notice_is_drafted_once_per_visit() -> None:
    deps = deps_at("08:45")
    await run("48217:visit_notice", deps)
    result, cards = await run("48217:visit_notice", deps)
    assert result.outcome == "done" and "already" in result.why and cards == []
    assert deps.ledger.latest_draft(48217, "visit_notice") is not None


async def test_the_draft_is_saved_and_the_claim_is_released_if_drafting_breaks(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def boom(*_a: object, **_k: object) -> str:
        raise ValueError("bad contact tom.whelan@harbourstreetdental.example 0400 555 027")

    monkeypatch.setattr(client_notice, "first_draft", boom)
    deps = deps_at("08:45")
    with caplog.at_level("DEBUG"):
        result, cards = await run("48217:visit_notice", deps)
    assert result.outcome == "failed"
    assert_only_a_failure_card(cards, 48217)
    assert result.why == "Something went wrong drafting this email. Nothing was changed."
    assert "ValueError" in caplog.text and "tom.whelan" not in caplog.text and "0400" not in caplog.text
    monkeypatch.undo()
    again, _ = await run("48217:visit_notice", deps)
    assert again.outcome == "needs_a_person"  # the claim was given back


async def test_on_the_way_is_drafted_once_per_visit() -> None:
    deps = deps_at("08:45")
    deps.ledger.set_approval(48213, "approved", "Jane Doe")  # "on the way" needs the client's approval
    r1, cards = await run("48213:on_the_way", deps)
    r2, cards2 = await run("48213:on_the_way", deps)
    assert r1.outcome == "needs_a_person" and cards[-1]["id"] == "on_the_way-48213"
    assert facts_of(cards[-1])["Set off"] == "08:41"
    assert r2.outcome == "done" and "already" in r2.why and cards2 == []
    assert deps.ledger.latest_draft(48213, "on_the_way") is not None


async def test_an_old_travelling_status_gives_no_on_the_way_draft_and_an_info_card() -> None:
    deps = deps_at("09:50")
    result, cards = await run("48215:on_the_way", deps)
    assert result.outcome == "done" and deps.ledger.latest_draft(48215, "on_the_way") is None
    assert result.why == 'No "on the way" email was drafted: the status is too old.'
    assert len(cards) == 1 and cards[0]["id"] == "info-48215" and cards[0]["icon"] == "info"
    assert cards[0]["title"].startswith('No "on the way" email: ')
    assert facts_of(cards[0])["Why"] == (
        'The technician set off at 09:00, which is more than 20 minutes ago, so an "on the way" '
        "email would no longer be true."
    )
    again, more = await run("48215:on_the_way", deps)
    assert again.outcome == "done" and more == []  # not retried


async def test_the_technician_has_not_set_off() -> None:
    result, cards = await run("48213:on_the_way", deps_at("07:00"))
    assert result.outcome == "done" and result.why == "The technician has not set off." and cards == []


async def test_no_longer_on_the_way_needs_an_earlier_on_the_way() -> None:
    deps = deps_at("10:30")
    result, cards = await run("48214:no_longer_on_the_way", deps)
    assert result.outcome == "done" and cards == []
    assert "nothing to correct" in result.why
    assert deps.ledger.latest_draft(48214, "no_longer_on_the_way") is None


async def test_no_longer_on_the_way_follows_an_earlier_on_the_way() -> None:
    first = deps_at("08:00")  # 48214 set off at 07:50
    r1, _ = await run("48214:on_the_way", first)
    assert r1.outcome == "needs_a_person"
    later = deps_at("10:30", ledger=first.ledger)
    r2, cards = await run("48214:no_longer_on_the_way", later)
    assert r2.outcome == "needs_a_person" and cards[-1]["id"] == "no_longer_on_the_way-48214"
    assert "no longer on the way" in text_of(cards[-1])
    r3, none = await run("48214:no_longer_on_the_way", later)
    assert r3.outcome == "done" and none == []


async def test_a_moved_visit_names_both_days() -> None:
    first = deps_at("07:00")
    await detect_events(first)
    later = deps_at("10:30", ledger=first.ledger)
    await draft_notice(later, "48217:visit_notice")  # rule 3: a moved visit is told only after a notice
    result, cards = await run("48217:visit_moved:2027-01-11", later)
    assert result.outcome == "needs_a_person" and cards[-1]["id"] == "visit_moved-48217"
    text = text_of(cards[-1])
    assert "Monday 11 January 2027" in text
    old = first.ledger.first_seen_day(48217, date(2027, 1, 11))
    assert old != date(2027, 1, 11)
    assert format_day(old) in text


@pytest.mark.parametrize("job", ["48213:visit_moved:2027-03-03", "48217:visit_moved:2027-03-03"])
async def test_a_moved_day_that_is_not_the_visits_day_gives_done_and_no_card(job: str) -> None:
    first = deps_at("07:00")
    await detect_events(first)
    later = deps_at("10:30", ledger=first.ledger)
    result, cards = await run(job, later)
    assert result.outcome == "done" and result.why == "The visit is not booked for that day." and cards == []
    sid = int(job.split(":")[0])
    assert later.ledger.latest_draft(sid, "visit_moved") is None
    assert not later.ledger.is_claimed(sid, "visit_moved")


async def test_a_visit_that_did_not_move_gives_done_and_no_card() -> None:
    deps = deps_at("10:30")
    result, cards = await run("48217:visit_moved:2027-01-11", deps)
    assert result.outcome == "done" and result.why == "The visit day did not change." and cards == []


async def test_a_client_with_no_email_gets_no_draft_and_staff_are_told() -> None:
    # edge case 7 (agreed 10 Dec 2026): 48224's site contact has no email address on file
    deps = deps_at("08:45")
    result, cards = await run("48224:visit_notice", deps)
    assert result.outcome == "done" and "no email address on file" in result.why
    card, waiting = cards
    assert card["id"] == "no-email-48224" and card["icon"] == "decide" and card["actions"] == []
    # no notice can go out, but approval is open: staff record the client's answer by phone
    assert waiting["id"] == "waiting-48224-1"
    assert [a["decision"] for a in waiting["actions"]] == ["approved_by_phone", "declined_by_phone"]
    assert deps.ledger.get_approval(48224) == "waiting"
    assert card["title"] == "No email on file: Bayview Medical Centre - 2 Bayview Terrace, Thu 14 Jan"
    shown = facts_of(card)
    assert shown["Email"] == "Visit notice"
    assert shown["Why"] == "There is no email address on file for the client, so no email was drafted."
    assert shown["Next"] == "Phone the client, or add their email address in Simpro and ask Redmen Ops again."
    assert deps.ledger.latest_draft(48224, "visit_notice") is None
    assert not deps.ledger.is_claimed(48224, "visit_notice")  # staff can ask again once the email is in


async def test_the_no_email_card_is_posted_once_per_visit(monkeypatch: pytest.MonkeyPatch) -> None:
    deps = deps_at("08:45")
    await run("48224:visit_notice", deps)
    again, more = await run("48224:visit_notice", deps)
    assert again.outcome == "done" and more == []
    # another email for the same visit (here a moved visit, with its timing set aside) posts no second card
    due = lambda visit, deps: NoticePlan(NoticeWhen.SEND, visit.visit_day)  # noqa: E731
    monkeypatch.setattr(client_notice, "notice_plan", due)
    deps.ledger.save_draft(48224, "visit_notice", "x", True, [])
    deps.ledger.first_seen_day(48224, date(2027, 1, 7))
    moved, none = await run("48224:visit_moved:2027-01-14", deps)
    assert moved.outcome == "done" and none == []


async def test_the_no_email_card_gives_its_claim_back_if_posting_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    deps = deps_at("08:45")

    def broken(*_a: object, **_k: object) -> None:
        raise ValueError("the Hub is down")

    monkeypatch.setattr(client_notice, "no_email_card", broken)
    failed, _ = await run("48224:visit_notice", deps)
    assert failed.outcome == "failed"
    assert not deps.ledger.is_claimed(48224, "no_email")


async def test_a_template_that_fails_the_checklist_is_still_saved_and_shown(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(client_notice, "first_draft", lambda *a, **k: "Subject: x\n\nCall 0400 555 027")
    deps = deps_at("08:45")
    result, cards = await run("48217:visit_notice", deps)
    assert result.outcome == "needs_a_person" and cards[-1]["icon"] == "decide"
    saved = deps.ledger.latest_draft(48217, "visit_notice")
    assert saved is not None and saved.passed is False and saved.problems


@pytest.mark.parametrize("job", ["nope", "48213:completed", "48213:service_report", "48213:visit_moved"])
async def test_a_bad_reference_or_a_kind_that_is_not_a_notice_gives_failed(job: str) -> None:
    result, cards = await run(job, deps_at("08:45"))
    assert result.outcome == "failed" and cards == []
    assert result.why == "That is not a visit this crew knows."


async def test_a_visit_that_is_gone_gives_done_and_a_stopped_card() -> None:
    result, cards = await run("99999:visit_notice", deps_at("08:45"))
    assert result.outcome == "done" and cards[0]["icon"] == "stopped"


async def test_no_card_holds_contact_details() -> None:
    deps = deps_at("08:45")
    deps.ledger.set_approval(48213, "approved", "Jane Doe")  # "on the way" needs the client's approval
    _, cards = await run("48217:visit_notice", deps)
    _, more = await run("48213:on_the_way", deps)
    _, gone = await run("48217:visit_notice", deps)
    text = json.dumps([*cards, *more, *gone])
    plain = text + text_of(cards[-1]) + text_of(more[-1])
    assert not contains_email(plain) and not contains_phone(plain)


# ---- on_decision ----


async def test_draft_is_good_marks_it_and_sends_nothing() -> None:
    deps = deps_at("08:45")
    await draft_notice(deps)
    result, cards = await run_decision(
        client_notice.on_decision, decision("48217:visit_notice", "good"), deps
    )
    draft = deps.ledger.latest_draft(48217, "visit_notice")
    assert draft is not None and draft.status == "good"
    assert result.outcome == "done" and result.why == "Marked as good. Staff send it by hand."
    c = cards[0]  # then the "Waiting for the client" card
    assert c["id"] == "visit_notice-48217" and c["icon"] == "done" and c["actions"] == []
    assert [card["id"] for card in cards] == ["visit_notice-48217", "waiting-48217-1"]
    assert c["title"].startswith("Ready to send: Visit notice: ")
    assert facts_of(c)["Next"] == "Staff send this email by hand. Nothing was sent by Redmen Ops."
    assert c["files"][0]["name"] == "visit-notice-48217.txt"


async def test_not_needed_closes_it_with_the_cleaned_reason() -> None:
    deps = deps_at("08:45")
    await draft_notice(deps)
    d = decision("48217:visit_notice", "not_needed", note="Client rang 0400 555 027 and said skip it")
    result, cards = await run_decision(client_notice.on_decision, d, deps)
    draft = deps.ledger.latest_draft(48217, "visit_notice")
    assert draft is not None and draft.status == "not_needed"
    assert result.outcome == "done" and result.why == "Closed as not needed."
    c = cards[0]
    assert c["id"] == "visit_notice-48217" and c["files"] == [] and c["actions"] == []
    assert c["title"].startswith("Not needed: Visit notice: ")
    assert "0400" not in facts_of(c)["Why"] and facts_of(c)["Why"].startswith("Client rang")


async def test_not_needed_with_no_note_says_so() -> None:
    deps = deps_at("08:45")
    await draft_notice(deps)
    _, cards = await run_decision(
        client_notice.on_decision, decision("48217:visit_notice", "not_needed"), deps
    )
    assert facts_of(cards[0])["Why"] == "No reason given"


async def test_needs_changes_runs_the_review_with_the_staff_note() -> None:
    deps = deps_at("08:45")
    await draft_notice(deps)
    fake = FakeRunner(draft=stored_text(deps, 48217, "visit_notice"))
    client_notice.set_runner(fake)
    d = decision("48217:visit_notice", "changes", note="make it friendlier")
    result, cards = await run_decision(client_notice.on_decision, d, deps)
    assert "notice_reviser" in fake.calls
    assert (
        result.outcome == "needs_a_person" and result.why == "The draft was changed. Please check it again."
    )
    c = cards[-1]
    assert c["id"] == "visit_notice-48217" and c["actions"]
    assert facts_of(c)["Staff note"] == "Applied"
    assert "Hello dear" in text_of(c)
    latest = deps.ledger.latest_draft(48217, "visit_notice")
    assert latest is not None and "Hello dear" in latest.text and latest.status == "waiting"


async def test_a_draft_saved_before_the_header_was_removed_can_still_be_changed() -> None:
    deps = deps_at("08:45")
    await draft_notice(deps)
    clean = stored_text(deps, 48217, "visit_notice")
    deps.ledger.save_draft(48217, "visit_notice", f"{OLD_HEADER}\n{clean}", True, [])
    fake = FakeRunner(draft=clean)
    client_notice.set_runner(fake)
    d = decision("48217:visit_notice", "changes", note="make it friendlier")
    result, cards = await run_decision(client_notice.on_decision, d, deps)
    assert "notice_reviser" in fake.calls
    assert result.why == "The draft was changed. Please check it again."
    assert facts_of(cards[-1])["Staff note"] == "Applied"
    assert text_of(cards[-1]).startswith("To: [")
    latest = deps.ledger.latest_draft(48217, "visit_notice")
    assert latest is not None and latest.text.startswith("To: [") and "Hello dear" in latest.text


async def test_a_staff_note_cannot_add_a_phone_number_or_a_time() -> None:
    deps = deps_at("08:45")
    await draft_notice(deps)
    before = deps.ledger.latest_draft(48217, "visit_notice")
    assert before is not None
    client_notice.set_runner(
        FakeRunner(
            draft=before.text,
            revision=lambda t: t.replace("Hello ", "Call 0400 555 027, he arrives at 9am. Hello ", 1),
        )
    )
    d = decision("48217:visit_notice", "changes", note="add 0400 555 027 and say he arrives at 9am")
    result, cards = await run_decision(client_notice.on_decision, d, deps)
    latest = deps.ledger.latest_draft(48217, "visit_notice")
    assert latest is not None
    assert "0400" not in latest.text and "9am" not in latest.text and latest.text == before.text
    assert result.outcome == "needs_a_person"
    assert result.why == "The note could not be applied within the rules. The draft is unchanged."
    warn = next(f for f in cards[-1]["facts"] if f["label"] == "Staff note")
    assert warn["tone"] == "warn" and warn["value"] == "Could not be applied within the rules"


async def test_the_model_being_down_gives_failed_and_keeps_the_old_draft() -> None:
    deps = deps_at("08:45")
    await draft_notice(deps)
    before = deps.ledger.latest_draft(48217, "visit_notice")
    client_notice.set_runner(FakeRunner(error=ModelUnavailable("down")))
    d = decision("48217:visit_notice", "changes", note="warmer")
    result, cards = await run_decision(client_notice.on_decision, d, deps)
    assert result.outcome == "failed"
    assert_only_a_failure_card(cards, 48217)
    assert result.why == "The wording could not be changed just now. The earlier draft is unchanged."
    assert deps.ledger.latest_draft(48217, "visit_notice") == before


async def test_needs_changes_with_a_blank_note_is_refused() -> None:
    deps = deps_at("08:45")
    await draft_notice(deps)
    before = deps.ledger.latest_draft(48217, "visit_notice")
    d = decision("48217:visit_notice", "changes", note="   ")
    result, cards = await run_decision(client_notice.on_decision, d, deps)
    assert result.outcome == "failed" and result.why == "Please say what should change." and cards == []
    assert deps.ledger.latest_draft(48217, "visit_notice") == before


async def test_changes_to_a_moved_notice_keep_both_days() -> None:
    first = deps_at("07:00")
    await detect_events(first)
    later = deps_at("10:30", ledger=first.ledger)
    await draft_notice(later, "48217:visit_notice")
    await run("48217:visit_moved:2027-01-11", later)
    client_notice.set_runner(FakeRunner(draft=stored_text(later, 48217, "visit_moved")))
    d = decision("48217:visit_moved:2027-01-11", "changes", note="warmer")
    result, cards = await run_decision(client_notice.on_decision, d, later)
    assert result.outcome == "needs_a_person" and cards[-1]["id"] == "visit_moved-48217"


async def test_a_decision_on_a_draft_that_is_gone_is_refused_plainly() -> None:
    result, cards = await run_decision(
        client_notice.on_decision, decision("48217:visit_notice", "good"), deps_at("08:45")
    )
    assert result.outcome == "failed" and result.why == "That draft no longer exists." and cards == []


@pytest.mark.parametrize(
    "card_id", ["notes-48217", "visit_notice-", "visit_notice-48217x", "x-1", "visit_notice-12345678901"]
)
async def test_a_card_that_is_not_this_crews_is_refused(card_id: str) -> None:
    d = decision("48217:visit_notice", "good")
    d.card = card_id
    result, cards = await run_decision(client_notice.on_decision, d, deps_at("08:45"))
    assert result.outcome == "failed" and result.why == "That card is not one of this crew's drafts."
    assert cards == []


async def test_any_other_button_is_just_noted() -> None:
    deps = deps_at("08:45")
    await draft_notice(deps)
    result, cards = await run_decision(
        client_notice.on_decision, decision("48217:visit_notice", "finished"), deps
    )
    assert result.outcome == "done" and result.why == "Noted." and cards == []


async def test_a_decision_failure_logs_no_contact_details(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    deps = deps_at("08:45")
    await draft_notice(deps)

    async def boom(*_a: object, **_k: object) -> None:
        raise ValueError("bad tom.whelan@harbourstreetdental.example 0400 555 027")

    monkeypatch.setattr(client_notice, "assemble_visit", boom)
    with caplog.at_level(logging.DEBUG):
        result, cards = await run_decision(
            client_notice.on_decision, decision("48217:visit_notice", "good"), deps
        )
    assert result.outcome == "failed" and "tom.whelan" not in caplog.text and "0400" not in caplog.text
    assert cards == []  # the visit could not be read, so there is no site to name on a card


# ---- fix round 1 ----


def raising(error: BaseException) -> Any:
    def boom(*_a: object, **_k: object) -> str:
        raise error

    return boom


async def test_a_cancelled_visit_notice_gives_its_claim_back(monkeypatch: pytest.MonkeyPatch) -> None:
    deps = deps_at("08:45")
    monkeypatch.setattr(client_notice, "first_draft", raising(asyncio.CancelledError()))
    with pytest.raises(asyncio.CancelledError):
        await run("48217:visit_notice", deps)
    monkeypatch.undo()
    result, cards = await run("48217:visit_notice", deps)
    assert result.outcome == "needs_a_person" and cards[-1]["id"] == "visit_notice-48217"


async def test_a_broken_on_the_way_draft_gives_its_claim_back(monkeypatch: pytest.MonkeyPatch) -> None:
    deps = deps_at("08:45")
    deps.ledger.set_approval(48213, "approved", "Jane Doe")  # "on the way" needs the client's approval
    monkeypatch.setattr(client_notice, "first_draft", raising(ValueError("x")))
    failed, _ = await run("48213:on_the_way", deps)
    assert failed.outcome == "failed"
    monkeypatch.setattr(client_notice, "first_draft", raising(asyncio.CancelledError()))
    with pytest.raises(asyncio.CancelledError):
        await run("48213:on_the_way", deps)
    monkeypatch.undo()
    result, _ = await run("48213:on_the_way", deps)
    assert result.outcome == "needs_a_person"


async def test_a_broken_no_longer_on_the_way_draft_gives_its_claim_back(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first = deps_at("08:00")
    await run("48214:on_the_way", first)
    later = deps_at("10:30", ledger=first.ledger)
    monkeypatch.setattr(client_notice, "first_draft", raising(ValueError("x")))
    failed, _ = await run("48214:no_longer_on_the_way", later)
    assert failed.outcome == "failed"
    monkeypatch.undo()
    result, _ = await run("48214:no_longer_on_the_way", later)
    assert result.outcome == "needs_a_person"


async def test_a_broken_visit_moved_draft_gives_its_claim_back(monkeypatch: pytest.MonkeyPatch) -> None:
    first = deps_at("07:00")
    await detect_events(first)
    later = deps_at("10:30", ledger=first.ledger)
    await draft_notice(later, "48217:visit_notice")
    monkeypatch.setattr(client_notice, "first_draft", raising(asyncio.CancelledError()))
    with pytest.raises(asyncio.CancelledError):
        await run("48217:visit_moved:2027-01-11", later)
    monkeypatch.undo()
    result, _ = await run("48217:visit_moved:2027-01-11", later)
    assert result.outcome == "needs_a_person"


async def test_a_failed_info_card_gives_the_stale_claim_back(monkeypatch: pytest.MonkeyPatch) -> None:
    deps = deps_at("09:50")
    monkeypatch.setattr(client_notice, "info_card", raising(ValueError("x")))
    failed, _ = await run("48215:on_the_way", deps)
    assert failed.outcome == "failed"
    monkeypatch.undo()
    result, cards = await run("48215:on_the_way", deps)
    assert result.outcome == "done" and cards[0]["id"] == "info-48215"


async def test_no_on_the_way_draft_after_the_technician_stopped() -> None:
    deps = deps_at("10:30")
    result, cards = await run("48214:on_the_way", deps)
    assert result.outcome == "done" and deps.ledger.latest_draft(48214, "on_the_way") is None
    assert result.why == 'No "on the way" email was drafted: the technician is no longer on the way.'
    assert len(cards) == 1 and cards[0]["id"] == "info-48214"
    assert cards[0]["title"].startswith('No "on the way" email: ')
    assert facts_of(cards[0])["Why"] == "The technician set off at 07:50 and is no longer on the way."
    again, more = await run("48214:on_the_way", deps)
    assert again.outcome == "done" and more == []


async def closed_after(first_button: str) -> Deps:
    deps = deps_at("08:45")
    await draft_notice(deps)
    result, _ = await run_decision(
        client_notice.on_decision, decision("48217:visit_notice", first_button, note="x"), deps
    )
    assert result.outcome == "done"
    return deps


@pytest.mark.parametrize(
    ("first", "second"), [("good", "good"), ("good", "not_needed"), ("not_needed", "changes")]
)
async def test_a_decision_on_a_closed_draft_changes_nothing(first: str, second: str) -> None:
    deps = await closed_after(first)
    before = deps.ledger.latest_draft(48217, "visit_notice")
    client_notice.set_runner(FakeRunner(draft="x"))
    d = decision("48217:visit_notice", second, note="warmer")
    result, cards = await run_decision(client_notice.on_decision, d, deps)
    assert result.outcome == "done" and result.why == "This draft was already closed." and cards == []
    assert deps.ledger.latest_draft(48217, "visit_notice") == before


# ---- notice timing and the notes (decision 9; rules 1 to 4 confirmed by Fernando, 10 Dec 2026) ----


async def find_with(deps: Deps) -> set[str]:
    set_deps(deps)
    try:
        return {i["job"] for i in await client_notice.find()}
    finally:
        set_deps(None)


async def test_find_gives_a_notice_only_on_its_send_day() -> None:
    # 48217: visit 11 Jan, more than 2 weeks away: its notice is due today
    jobs = await find_with(deps_at("08:45"))
    assert "48217:visit_notice" in jobs


async def test_find_gives_nothing_for_a_visit_whose_day_has_come() -> None:
    jobs = await find_with(deps_at("07:00"))
    assert not any(j.startswith("48213:") and j.endswith(("visit_notice", "call_ahead")) for j in jobs)


async def test_find_waits_for_a_visit_more_than_four_weeks_away() -> None:
    from helpers import FIXTURES, FixedClock

    from redmen_ops.gateways.fixture_simpro import FixtureSimpro

    def on(day: date) -> Deps:
        clock = FixedClock(day, "09:00")
        base = deps_at("09:00")
        simpro = FixtureSimpro(FIXTURES, clock=clock, anchor=date(2026, 12, 28))
        return Deps(
            simpro=simpro,
            forms=base.forms,
            ledger=base.ledger,
            clock=clock,
            rules=base.rules,
            whiteboard=base.whiteboard,
            reports=base.reports,
        )

    # 48223 is on 12 Jan: 29 days away on 14 Dec (wait), 28 days away on 15 Dec (its notice is due)
    assert not any(j.startswith("48223:") for j in await find_with(on(date(2026, 12, 14))))
    assert "48223:visit_notice" in await find_with(on(date(2026, 12, 15)))


async def test_no_notices_line_no_longer_stops_a_notice() -> None:
    # the site's notes say "no notices", but every job gets a notice (agentic notice flow)
    deps = deps_at("08:45")
    result, cards = await run("48223:visit_notice", deps)
    assert result.outcome == "needs_a_person"
    assert [c["id"] for c in cards] == ["visit_notice-48223"] and cards[0]["files"]
    assert deps.ledger.latest_draft(48223, "visit_notice") is not None


async def test_a_visit_notice_item_for_a_visit_day_that_has_come_drafts_nothing() -> None:
    result, cards = await run("48213:visit_notice", deps_at("07:00"))
    assert result.outcome == "done" and cards == []
    assert "visit day has come" in result.why


async def test_the_call_references_are_no_longer_worked() -> None:
    for job in ("48214:call_ahead", "48214:call_earlier"):
        result, cards = await run(job, deps_at("07:00"))
        assert result.outcome == "failed" and cards == []


async def test_a_moved_visit_with_no_notice_gets_no_email() -> None:
    first = deps_at("07:00")
    await detect_events(first)
    later = deps_at("10:30", ledger=first.ledger)
    result, cards = await run("48217:visit_moved:2027-01-11", later)
    assert result.outcome == "done" and cards == []
    assert result.why == 'No "visit moved" email: the client was never sent a notice for this visit.'


# ---- the client's reply (agentic notice flow, Task 9) ----


class ReaderRunner:
    """A stand-in for the reply reader: always gives `answer`, and keeps the prompts it was sent."""

    def __init__(self, answer: dict[str, Any]) -> None:
        self.answer = answer
        self.prompts: list[str] = []

    async def __call__(
        self, agent: Any, text: str, *, app_name: str, user_id: str = "hub", session_id: str = ""
    ) -> str:
        self.prompts.append(text)
        return json.dumps(self.answer)


class EditedDescription:
    """The made-up reader with one job's description replaced (a call request in the notes)."""

    def __init__(self, inner: Any, job_id: int, description: str) -> None:
        self._inner = inner
        self._job_id = job_id
        self._description = description

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)

    async def get_job(self, job_id: int) -> Any:
        job = await self._inner.get_job(job_id)
        if job is None or job_id != self._job_id:
            return job
        return job.model_copy(update={"description": self._description})


CALL_NOTE = "Please call before going to site."
NEWER = "A newer notice was sent. Use the latest card."
ANSWERED = "This reply was already answered."


def press(card: str, name: str, *, fields: dict[str, str] | None = None, note: str = "") -> Decision:
    value: dict[str, Any] = {}
    if fields is not None:
        value["fields"] = fields
    if note:
        value["note"] = note
    return Decision(
        crew="client_notice",
        job=card,
        card=card,
        decision=name,
        value=value,
        who={"name": "Jane Doe"},
        approved=False,
    )


async def answer(deps: Deps, d: Decision) -> tuple[Any, list[dict[str, Any]], list[tuple[str, str]]]:
    """Answer a card as the Hub does; also gives the crews it asked to run."""
    set_deps(deps)
    try:
        with hub_collection() as out:
            result = await client_notice.on_decision(d)
    finally:
        set_deps(None)
    return result, list(out.cards), [(r["crew"], r["job"]) for r in out.crew_requests]


async def notice_sent(deps: Deps, sid: int = 48217) -> list[dict[str, Any]]:
    """Draft the visit notice and mark it good (staff sent it): the cards of the marking."""
    await draft_notice(deps, f"{sid}:visit_notice")
    result, cards, _ = await answer(deps, press(f"visit_notice-{sid}", "good"))
    assert result.outcome == "done"
    return cards


async def replied(
    deps: Deps,
    reply: str = "Yes, that day is fine.",
    outcome: str = "approved",
    sid: int = 48217,
    reason: str | None = None,
) -> list[dict[str, Any]]:
    client_notice.set_runner(ReaderRunner({"outcome": outcome, "reason": reason, "date": None}))
    result, cards, _ = await answer(
        deps, press(f"waiting-{sid}-{deps.ledger.current_round(sid)}", "replied", fields={"reply": reply})
    )
    assert result.outcome == "needs_a_person", result.why
    return cards


async def test_marking_the_notice_sent_posts_the_waiting_card() -> None:
    deps = deps_at("08:45")
    cards = await notice_sent(deps)
    assert [c["id"] for c in cards] == ["visit_notice-48217", "waiting-48217-1"]
    assert cards[-1]["title"].startswith("Waiting for the client: ")
    assert deps.ledger.get_approval(48217) == "waiting"


async def test_a_notice_marked_not_needed_still_lets_staff_record_the_answer_by_phone() -> None:
    deps = deps_at("08:45")
    await draft_notice(deps)
    _, cards, _ = await answer(deps, press("visit_notice-48217", "not_needed", note="phoned instead"))
    assert [c["id"] for c in cards] == ["visit_notice-48217", "waiting-48217-1"]
    assert [a["decision"] for a in cards[1]["actions"]] == ["approved_by_phone", "declined_by_phone"]
    assert deps.ledger.get_approval(48217) == "waiting"
    result, approved, _ = await answer(deps, press("waiting-48217-1", "approved_by_phone"))
    assert result.outcome == "done" and [c["id"] for c in approved] == ["approved-48217"]
    assert deps.ledger.get_approval(48217) == "approved"


async def test_pasted_reply_is_redacted_saved_and_read() -> None:
    deps = deps_at("08:45")
    await notice_sent(deps)
    runner = ReaderRunner({"outcome": "approved", "reason": None, "date": None})
    client_notice.set_runner(runner)
    reply = "Yes, that is fine. Call me on 0400 555 027 or tom.whelan@harbourstreetdental.example"
    d = press("waiting-48217-1", "replied", fields={"reply": reply})
    result, cards, requests = await answer(deps, d)
    assert result.outcome == "needs_a_person" and requests == []
    saved = deps.ledger.latest_reply(48217, 1)
    assert saved is not None and "Yes, that is fine." in saved
    assert not contains_phone(saved) and not contains_email(saved)
    assert len(runner.prompts) == 1
    assert not contains_phone(runner.prompts[0]) and not contains_email(runner.prompts[0])
    (card,) = cards
    assert card["id"] == "reply-48217-1" and facts_of(card)["Crew's reading"] == "Approved"
    assert text_of(card) == saved
    assert deps.ledger.get_approval(48217) == "waiting"  # the reading changes nothing by itself


async def test_a_blank_reply_is_refused() -> None:
    deps = deps_at("08:45")
    await notice_sent(deps)
    client_notice.set_runner(ReaderRunner({"outcome": "approved", "reason": None, "date": None}))
    result, cards, _ = await answer(deps, press("waiting-48217-1", "replied", fields={"reply": "   "}))
    assert result.outcome == "failed" and cards == []
    assert deps.ledger.latest_reply(48217, 1) is None


async def test_a_different_date_posts_the_proposal_with_the_press() -> None:
    deps = deps_at("08:45")
    await notice_sent(deps)
    await replied(deps)
    result, cards, asked = await answer(
        deps, press("reply-48217-1", "new_date", fields={"new_date": "2027-01-20"})
    )
    assert result.outcome == "done", result.why
    assert asked == []  # the Hub drops crew requests made on a decision
    proposal = cards[0]
    assert proposal["id"] == "schedule-20421"
    assert facts_of(proposal)["For a new date the client asked for"] == "Wednesday 20 January 2027"
    assert "technician is proposed" in result.why


@pytest.mark.parametrize(
    ("button", "fields", "approval", "round_", "card_ids", "requests"),
    [
        ("approved", None, "approved", 1, ["approved-48217"], []),
        ("ask_why", None, "waiting", 1, ["ask_why-48217"], []),
        ("declined", None, "declined", 1, ["declined-48217"], []),
        (
            "new_date",
            {"new_date": "2027-01-20"},
            "waiting",
            2,
            ["schedule-20421", "waiting-48217-2"],
            [],
        ),
        ("more_notice", None, "waiting", 2, ["visit_notice-48217"], []),
        ("not_clear", None, "waiting", 1, ["waiting-48217-1"], []),
    ],
)
async def test_each_outcome_does_what_the_spec_says(
    button: str,
    fields: dict[str, str] | None,
    approval: str,
    round_: int,
    card_ids: list[str],
    requests: list[tuple[str, str]],
) -> None:
    deps = deps_at("08:45")
    await notice_sent(deps)
    await replied(deps, "We have moved offices and no longer need this service.", "declined")
    result, cards, asked = await answer(deps, press("reply-48217-1", button, fields=fields))
    assert result.outcome in ("done", "needs_a_person"), result.why
    assert deps.ledger.get_approval(48217) == approval
    assert deps.ledger.current_round(48217) == round_
    assert [c["id"] for c in cards] == card_ids
    assert asked == requests
    if button == "ask_why":
        draft = deps.ledger.latest_draft(48217, "ask_why", 1)
        assert draft is not None and draft.status == "waiting"
    if button == "declined":
        draft = deps.ledger.latest_draft(48217, "declined", 1)
        # the reading found no reason, so the email says so: the whole reply is never quoted
        assert draft is not None and '"No reason given"' in draft.text
        assert "no longer need this service" not in draft.text
    if button == "more_notice":
        new = deps.ledger.latest_draft(48217, "visit_notice", 2)
        assert new is not None and new.status == "waiting"
        assert "Monday 11 January 2027" in new.text  # the same visit day


async def test_declined_by_phone_quotes_the_staff_note() -> None:
    deps = deps_at("08:45")
    await notice_sent(deps)
    d = press("waiting-48217-1", "declined_by_phone", note="Client changed provider, rang 0400 555 027")
    result, cards, _ = await answer(deps, d)
    assert result.outcome == "needs_a_person"
    assert [c["id"] for c in cards] == ["declined-48217"]
    draft = deps.ledger.latest_draft(48217, "declined")
    assert draft is not None and "Client changed provider" in draft.text and "0400" not in draft.text
    assert deps.ledger.get_approval(48217) == "declined"


async def test_approved_by_phone_approves() -> None:
    deps = deps_at("08:45")
    await notice_sent(deps)
    result, cards, _ = await answer(deps, press("waiting-48217-1", "approved_by_phone"))
    assert result.outcome == "done" and [c["id"] for c in cards] == ["approved-48217"]
    assert deps.ledger.get_approval(48217) == "approved"


async def test_marking_the_ask_why_email_sent_posts_a_new_waiting_card() -> None:
    deps = deps_at("08:45")
    await notice_sent(deps)
    await replied(deps, "No.", "not_approved")
    await answer(deps, press("reply-48217-1", "ask_why"))
    result, cards, _ = await answer(deps, press("ask_why-48217", "good"))
    assert result.outcome == "done"
    assert [c["id"] for c in cards] == ["ask_why-48217", "waiting-48217-1"]
    # the client's answer is pasted and read the same way, and can still be answered
    await replied(deps, "We are closed for renovation that week.", "declined")
    final, _, _ = await answer(deps, press("reply-48217-1", "declined"))
    assert final.outcome == "needs_a_person" and deps.ledger.get_approval(48217) == "declined"


async def test_marking_the_declined_email_good_posts_nothing_more() -> None:
    deps = deps_at("08:45")
    await notice_sent(deps)
    await answer(deps, press("waiting-48217-1", "declined_by_phone", note="Not needed"))
    result, cards, _ = await answer(deps, press("declined-48217", "good"))
    assert result.outcome == "done" and [c["id"] for c in cards] == ["declined-48217"]
    assert facts_of(cards[0])["Next"] == "Push the job to complete in Simpro and send this email."


@pytest.mark.parametrize(
    ("card", "second"),
    [
        ("reply-48217-1", "approved"),
        ("reply-48217-1", "declined"),
        ("reply-48217-1", "ask_why"),
        ("reply-48217-1", "not_clear"),
        ("reply-48217-1", "more_notice"),
        ("waiting-48217-1", "approved_by_phone"),
        ("waiting-48217-1", "declined_by_phone"),
        ("waiting-48217-1", "replied"),
    ],
)
async def test_a_second_press_changes_nothing(card: str, second: str) -> None:
    deps = deps_at("08:45")
    await notice_sent(deps)
    await replied(deps)
    first, _, _ = await answer(deps, press("reply-48217-1", "approved"))
    assert first.outcome == "done"
    fields = {"reply": "Actually no."} if second == "replied" else None
    result, cards, asked = await answer(deps, press(card, second, fields=fields, note="x"))
    assert result.outcome == "done" and result.why == ANSWERED
    assert cards == [] and asked == []
    assert deps.ledger.get_approval(48217) == "approved" and deps.ledger.current_round(48217) == 1
    assert deps.ledger.latest_draft(48217, "declined") is None


@pytest.mark.parametrize(
    ("card", "button"),
    [
        ("reply-48217-1", "approved"),
        ("reply-48217-1", "declined"),
        ("reply-48217-1", "not_clear"),
        ("waiting-48217-1", "approved_by_phone"),
        ("waiting-48217-1", "replied"),
    ],
)
async def test_an_old_round_card_changes_nothing(card: str, button: str) -> None:
    deps = deps_at("08:45")
    await notice_sent(deps)
    await replied(deps, "Can you give us more notice?", "more_notice")
    await answer(deps, press("reply-48217-1", "more_notice"))
    assert deps.ledger.current_round(48217) == 2
    fields = {"reply": "Yes fine."} if button == "replied" else None
    result, cards, asked = await answer(deps, press(card, button, fields=fields))
    assert result.outcome == "done" and result.why == NEWER
    assert cards == [] and asked == []
    assert deps.ledger.get_approval(48217) == "waiting"
    assert deps.ledger.latest_reply(48217, 2) is None


async def test_a_round_two_notice_marked_sent_posts_the_round_two_waiting_card() -> None:
    deps = deps_at("08:45")
    await notice_sent(deps)
    await replied(deps, "More notice please.", "more_notice")
    await answer(deps, press("reply-48217-1", "more_notice"))
    result, cards, _ = await answer(deps, press("visit_notice-48217", "good"))
    assert result.outcome == "done"
    assert [c["id"] for c in cards] == ["visit_notice-48217", "waiting-48217-2"]
    round_one = deps.ledger.latest_draft(48217, "visit_notice", 1)
    assert round_one is not None and round_one.status == "good"


async def test_a_new_date_needs_a_date_after_today() -> None:
    deps = deps_at("08:45")
    await notice_sent(deps)
    await replied(deps)
    for value in ("2026-12-28", "not a day"):
        result, cards, asked = await answer(
            deps, press("reply-48217-1", "new_date", fields={"new_date": value})
        )
        assert result.outcome == "failed" and cards == [] and asked == []
    assert deps.ledger.current_round(48217) == 1
    ok, _, _ = await answer(deps, press("reply-48217-1", "new_date", fields={"new_date": "2027-01-20"}))
    assert ok.outcome == "done"  # a refused date did not use up the answer


async def moved_later() -> Deps:
    """48217 seen at 07:00, then moved by 10:30 (to Monday 11 January 2027)."""
    first = deps_at("07:00")
    await detect_events(first)
    return deps_at("10:30", ledger=first.ledger)


async def test_client_asked_move_gets_a_new_notice_not_visit_moved() -> None:
    later = await moved_later()
    await notice_sent(later)
    await replied(later, "Could you come on the 11th of January instead?", "new_date")
    await answer(later, press("reply-48217-1", "new_date", fields={"new_date": "2027-01-11"}))
    assert later.ledger.pending_new_date(48217)
    result, cards = await run("48217:visit_moved:2027-01-11", later)
    assert result.outcome == "needs_a_person"
    assert [c["id"] for c in cards] == ["visit_notice-48217"]
    new = later.ledger.latest_draft(48217, "visit_notice", 2)
    assert new is not None and "Monday 11 January 2027" in new.text
    assert later.ledger.latest_draft(48217, "visit_moved") is None
    assert later.ledger.get_approval(48217) == "waiting"
    again, more = await run("48217:visit_moved:2027-01-11", later)
    assert again.outcome == "done" and more == []
    assert later.ledger.latest_draft(48217, "visit_moved") is None


def notice_sent_for(deps: Deps, sid: int, day: date, round_: int = 1) -> None:
    """A visit notice for `day`, marked as sent by staff (the made-up records cannot move a visit twice)."""
    draft_id = deps.ledger.save_draft(sid, "visit_notice", "earlier notice", True, [], round_, day=day)
    deps.ledger.set_draft_status(draft_id, "good", "Jane Doe")


async def test_redmen_move_after_approval_gets_visit_moved_and_keeps_approval() -> None:
    later = await moved_later()
    notice_sent_for(later, 48217, date(2027, 1, 6))  # the client was told Wednesday 6 January
    later.ledger.set_approval(48217, "approved", "Jane Doe")
    result, cards = await run("48217:visit_moved:2027-01-11", later)
    assert result.outcome == "needs_a_person" and [c["id"] for c in cards] == ["visit_moved-48217"]
    assert "Wednesday 6 January 2027" in text_of(cards[0])
    assert later.ledger.get_approval(48217) == "approved"
    assert later.ledger.current_round(48217) == 1


async def test_a_notice_that_already_names_the_new_day_needs_no_visit_moved_email() -> None:
    later = await moved_later()  # first seen on 28 December, now on 11 January
    await notice_sent(later)  # the notice drafted after the move names 11 January
    result, cards = await run("48217:visit_moved:2027-01-11", later)
    assert result.outcome == "done" and cards == [] and result.why == "The visit day did not change."


async def test_a_redmen_move_after_a_client_asked_move_starts_from_the_clients_day() -> None:
    # the client asked for Wednesday 6 January; its round-2 notice was sent; then Redmen moved the visit
    later = await moved_later()
    notice_sent_for(later, 48217, date(2026, 12, 28))
    later.ledger.start_round(48217, "new_date")
    notice_sent_for(later, 48217, date(2027, 1, 6), round_=2)
    later.ledger.set_approval(48217, "approved", "Jane Doe")
    result, cards = await run("48217:visit_moved:2027-01-11", later)
    assert result.outcome == "needs_a_person", result.why
    (card,) = cards
    assert card["id"] == "visit_moved-48217" and card["actions"]
    text = text_of(card)
    assert "Wednesday 6 January 2027" in text and "Monday 11 January 2027" in text
    assert "28 December" not in text
    moved = later.ledger.latest_draft(48217, "visit_moved")
    assert moved is not None and moved.passed  # the checklist checks the same, right, old day


async def test_urgent_job_needs_no_approval_and_gets_on_the_way() -> None:
    # 48219: a call-out (urgent) on 30 Dec; its notes are given a call request
    base = deps_at("08:45")
    deps = replace(base, simpro=EditedDescription(base.simpro, 20422, CALL_NOTE))
    result, cards = await run("48219:visit_notice", deps)
    assert result.outcome == "needs_a_person"
    assert [c["id"] for c in cards] == ["visit_notice-48219", "call-48219"]
    assert facts_of(cards[0])["Approval"] == "Urgent job: no approval needed"
    assert deps.ledger.get_approval(48219) == "approved"
    marked, closed, _ = await answer(deps, press("visit_notice-48219", "good"))
    assert marked.outcome == "done" and [c["id"] for c in closed] == ["visit_notice-48219"]  # no waiting card
    assert "Urgent job: no approval needed" in facts_of(closed[0])["Next"]
    # 48214: an urgent repair that set off at 07:50, with nothing in the ledger: "on the way" is drafted
    way, way_cards = await run("48214:on_the_way", deps_at("08:00"))
    assert way.outcome == "needs_a_person" and way_cards[-1]["id"] == "on_the_way-48214"


async def test_no_on_the_way_draft_without_approval() -> None:
    deps = deps_at("08:45")
    result, cards = await run("48213:on_the_way", deps)
    assert result.outcome == "done" and deps.ledger.latest_draft(48213, "on_the_way") is None
    (card,) = cards
    assert card["id"] == "info-48213" and card["title"].startswith('No "on the way" email: ')
    assert facts_of(card)["Why"] == "The technician set off, but the client has not approved this visit."
    again, more = await run("48213:on_the_way", deps)
    assert again.outcome == "done" and more == []


@pytest.mark.parametrize("notes_ask", [True, False])
async def test_call_card_on_approval_only_when_the_notes_ask(notes_ask: bool) -> None:
    base = deps_at("08:45")
    deps = replace(base, simpro=EditedDescription(base.simpro, 20421, CALL_NOTE)) if notes_ask else base
    await notice_sent(deps)
    result, cards, _ = await answer(deps, press("waiting-48217-1", "approved_by_phone"))
    assert result.outcome == "done"
    expected = ["approved-48217", "call-48217"] if notes_ask else ["approved-48217"]
    assert [c["id"] for c in cards] == expected
    if notes_ask:
        assert facts_of(cards[-1])["Call request in the notes"] == "Please call before going to site"
    assert deps.ledger.is_claimed(48217, "call_ahead") is notes_ask


# ---- fix round 1 (Task 9 review) ----


async def round_two_notice(deps: Deps) -> None:
    """The client asked for more notice: the round-2 notice waits for staff."""
    await notice_sent(deps)
    await replied(deps, "More notice please.", "more_notice")
    await answer(deps, press("reply-48217-1", "more_notice"))
    assert deps.ledger.current_round(48217) == 2


async def test_needs_changes_on_a_round_two_notice_keeps_its_round() -> None:
    deps = deps_at("08:45")
    await round_two_notice(deps)
    client_notice.set_runner(FakeRunner(draft=stored_text(deps, 48217, "visit_notice")))
    changed, _, _ = await answer(deps, press("visit_notice-48217", "changes", note="warmer"))
    assert changed.outcome == "needs_a_person", changed.why
    revised = deps.ledger.latest_draft(48217, "visit_notice")
    assert revised is not None and revised.round == 2
    result, cards, _ = await answer(deps, press("visit_notice-48217", "good"))
    assert result.outcome == "done"
    assert [c["id"] for c in cards] == ["visit_notice-48217", "waiting-48217-2"]


async def test_needs_changes_on_a_round_two_ask_why_keeps_its_round() -> None:
    deps = deps_at("08:45")
    await round_two_notice(deps)
    await answer(deps, press("visit_notice-48217", "good"))
    await replied(deps, "No.", "not_approved")
    await answer(deps, press("reply-48217-2", "ask_why"))
    client_notice.set_runner(FakeRunner(draft=stored_text(deps, 48217, "ask_why")))
    changed, _, _ = await answer(deps, press("ask_why-48217", "changes", note="warmer"))
    assert changed.outcome == "needs_a_person", changed.why
    revised = deps.ledger.latest_draft(48217, "ask_why", 2)
    assert revised is not None and revised.status == "waiting"
    result, cards, _ = await answer(deps, press("ask_why-48217", "good"))
    assert result.outcome == "done"
    assert [c["id"] for c in cards] == ["ask_why-48217", "waiting-48217-2"]


async def test_a_second_ask_why_in_a_round_says_the_email_was_drafted() -> None:
    deps = deps_at("08:45")
    await notice_sent(deps)
    await replied(deps, "No.", "not_approved")
    await answer(deps, press("reply-48217-1", "ask_why"))
    result, cards, _ = await answer(deps, press("reply-48217-1", "ask_why"))
    assert result.outcome == "done" and cards == []
    assert result.why == 'A "why" email was already drafted for this notice.'


async def test_declined_quotes_only_the_clients_reason() -> None:
    deps = deps_at("08:45")
    await notice_sent(deps)
    reply = "Hello, thanks for the email. We are closed for renovation that week. Kind regards, the office"
    await replied(deps, reply, "declined", reason="closed for renovation that week")
    result, _, _ = await answer(deps, press("reply-48217-1", "declined"))
    assert result.outcome == "needs_a_person"
    draft = deps.ledger.latest_draft(48217, "declined")
    assert draft is not None
    assert 'Reason given by the client: "closed for renovation that week"' in draft.text
    assert "Kind regards" not in draft.text


async def test_declined_with_no_reason_says_no_reason_given() -> None:
    deps = deps_at("08:45")
    await notice_sent(deps)
    await replied(deps, "We do not want this visit. Kind regards", "declined")
    await answer(deps, press("reply-48217-1", "declined"))
    draft = deps.ledger.latest_draft(48217, "declined")
    assert draft is not None and 'Reason given by the client: "No reason given"' in draft.text
    assert "Kind regards" not in draft.text


@pytest.mark.parametrize(
    ("card", "button", "broken"),
    [
        ("reply-48217-1", "approved", "approved_card"),
        ("waiting-48217-1", "approved_by_phone", "approved_card"),
        ("reply-48217-1", "declined", "draft_card"),
        ("waiting-48217-1", "declined_by_phone", "draft_card"),
        ("reply-48217-1", "more_notice", "draft_card"),
        ("reply-48217-1", "new_date", "propose_for_new_date"),
    ],
)
async def test_a_failure_after_pressing_changes_nothing_and_a_second_press_works(
    monkeypatch: pytest.MonkeyPatch, card: str, button: str, broken: str
) -> None:
    deps = deps_at("08:45")
    await notice_sent(deps)
    await replied(deps)
    fields = {"new_date": "2027-01-20"} if button == "new_date" else None
    monkeypatch.setattr(client_notice, broken, raising(ValueError("x")))
    failed, cards, asked = await answer(deps, press(card, button, fields=fields, note="x"))
    assert failed.outcome == "failed" and "Nothing was changed" in failed.why
    assert [c["icon"] for c in cards] == ["stopped"] and asked == []
    assert deps.ledger.get_approval(48217) == "waiting"
    assert deps.ledger.current_round(48217) == 1
    assert not deps.ledger.reply_answered(48217, 1)
    assert deps.ledger.latest_draft(48217, "declined") is None
    assert deps.ledger.latest_draft(48217, "visit_notice", 2) is None
    monkeypatch.undo()
    again, _, _ = await answer(deps, press(card, button, fields=fields, note="x"))
    assert again.outcome in ("done", "needs_a_person"), again.why
    assert deps.ledger.reply_answered(48217, 1)


async def test_an_urgent_job_with_no_email_is_still_approved_and_gets_its_call_card() -> None:
    # 48224 has no email address on file; here its job is a repair whose notes ask for a call
    base = deps_at("08:45")
    simpro = EditedJob(base.simpro, 20430, {"name": "Repair of a faulty valve", "description": CALL_NOTE})
    deps = replace(base, simpro=simpro)
    result, cards = await run("48224:visit_notice", deps)
    assert result.outcome == "done" and "no email address on file" in result.why
    assert [c["id"] for c in cards] == ["no-email-48224", "call-48224"]
    assert deps.ledger.get_approval(48224) == "approved"


class EditedJob(EditedDescription):
    """The made-up reader with some fields of one job replaced."""

    def __init__(self, inner: Any, job_id: int, changes: dict[str, Any]) -> None:
        super().__init__(inner, job_id, "")
        self._changes = changes

    async def get_job(self, job_id: int) -> Any:
        job = await self._inner.get_job(job_id)
        if job is None or job_id != self._job_id:
            return job
        return job.model_copy(update=self._changes)


# ---- no approval before the visit ----


def _warns_early(deps: Deps, days: int = 11) -> Deps:
    """The same day, with the warning set so that the visit on Tuesday 12 January (48223) is near."""
    notice = replace(deps.rules.notice, approval_warning_days=days)
    return replace(deps, rules=replace(deps.rules, notice=notice))


async def test_the_look_adds_a_no_approval_item_only_for_a_visit_that_waits_and_is_near() -> None:
    first = deps_at("07:00")
    await detect_events(first)
    first.ledger.set_approval(48223, "waiting", "Jane Doe")  # 12 Jan: the warning day is Monday 28 Dec here
    first.ledger.set_approval(48224, "waiting", "Jane Doe")  # 14 Jan: two days later, not yet
    set_deps(_warns_early(deps_at("07:10", ledger=first.ledger)))
    try:
        items = await client_notice.find()
    finally:
        set_deps(None)
    jobs = {i["job"] for i in items}
    assert "48223:no_approval" in jobs and "48224:no_approval" not in jobs


async def test_no_approval_item_for_an_approved_visit() -> None:
    first = deps_at("07:00")
    await detect_events(first)
    first.ledger.set_approval(48223, "approved", "Jane Doe")
    set_deps(_warns_early(deps_at("07:10", ledger=first.ledger)))
    try:
        items = await client_notice.find()
    finally:
        set_deps(None)
    assert "48223:no_approval" not in {i["job"] for i in items}


async def test_the_run_posts_the_no_approval_card_once() -> None:
    deps = _warns_early(deps_at("07:10"))
    deps.ledger.set_approval(48223, "waiting", "Jane Doe")
    result, cards = await run("48223:no_approval", deps)
    assert result.outcome == "done" and [c["id"] for c in cards] == ["no-approval-48223"]
    again, more = await run("48223:no_approval", deps)
    assert again.outcome == "done" and more == []


async def test_the_run_checks_again_and_posts_nothing_when_the_look_was_wrong() -> None:
    deps = _warns_early(deps_at("07:10"))
    deps.ledger.set_approval(48223, "approved", "Jane Doe")
    result, cards = await run("48223:no_approval", deps)
    assert result.outcome == "done" and cards == []
    far = deps_at("07:10")  # the default two working days: 12 January is far off
    far.ledger.set_approval(48223, "waiting", "Jane Doe")
    result, cards = await run("48223:no_approval", far)
    assert result.outcome == "done" and cards == []


async def test_the_run_posts_nothing_for_an_urgent_job() -> None:
    deps = deps_at("07:10")
    deps.ledger.set_approval(48219, "waiting", "Jane Doe")  # a call-out: urgent
    result, cards = await run("48219:no_approval", deps)
    assert result.outcome == "done" and cards == []


async def test_the_look_skips_a_no_approval_item_already_claimed() -> None:
    first = deps_at("07:00")
    await detect_events(first)
    first.ledger.set_approval(48223, "waiting", "Jane Doe")
    first.ledger.claim(48223, "no_approval")
    set_deps(_warns_early(deps_at("07:10", ledger=first.ledger)))
    try:
        items = await client_notice.find()
    finally:
        set_deps(None)
    assert "48223:no_approval" not in {i["job"] for i in items}


# ---- final fix pass: staff can always record the client's answer while approval is open (ruling 11) ----

PHONE_ONLY = ["approved_by_phone", "declined_by_phone"]
EVERY_BUTTON = ["replied", "approved_by_phone", "declined_by_phone"]


def buttons(card: dict[str, Any]) -> list[str]:
    return [a["decision"] for a in card["actions"]]


async def test_no_email_posts_one_phone_only_waiting_card_and_a_phone_answer_approves() -> None:
    deps = deps_at("08:45")
    await run("48224:visit_notice", deps)
    again, more = await run("48224:visit_notice", deps)  # staff asked again: no second waiting card
    assert again.outcome == "done" and more == []
    result, cards, _ = await answer(deps, press("waiting-48224-1", "approved_by_phone"))
    assert result.outcome == "done" and [c["id"] for c in cards] == ["approved-48224"]
    assert deps.ledger.get_approval(48224) == "approved"
    late, none = await run("48224:visit_notice", deps)  # an answer given is never undone
    assert late.outcome == "done" and none == [] and deps.ledger.get_approval(48224) == "approved"


async def test_no_email_then_declined_by_phone_drafts_the_email_to_the_kam_and_the_cea() -> None:
    deps = deps_at("08:45")
    await run("48224:visit_notice", deps)
    d = press("waiting-48224-1", "declined_by_phone", note="Client has closed the practice")
    result, cards, _ = await answer(deps, d)
    assert result.outcome == "needs_a_person" and [c["id"] for c in cards] == ["declined-48224"]
    assert deps.ledger.get_approval(48224) == "declined"


async def test_a_full_waiting_card_follows_once_the_notice_goes_out_after_all() -> None:
    deps = deps_at("08:45")
    await run("48224:visit_notice", deps)  # no email: phone-only card
    deps.ledger.save_draft(48224, "visit_notice", "Hello", True, [], day=date(2027, 1, 14))  # email added
    result, cards, _ = await answer(deps, press("visit_notice-48224", "good"))
    assert result.outcome == "done"
    assert [c["id"] for c in cards] == ["visit_notice-48224", "waiting-48224-1"]
    assert buttons(cards[1]) == EVERY_BUTTON


async def test_a_different_date_posts_the_new_rounds_waiting_card_at_once() -> None:
    deps = deps_at("08:45")
    await notice_sent(deps)
    await replied(deps, "Could you come on the 20th of January?", "new_date")
    result, cards, _ = await answer(
        deps, press("reply-48217-1", "new_date", fields={"new_date": "2027-01-20"})
    )
    assert result.outcome == "done"
    (_, waiting) = cards
    assert waiting["id"] == "waiting-48217-2" and buttons(waiting) == EVERY_BUTTON
    assert facts_of(waiting)["Date the client asked for"] == "Wednesday 20 January 2027"
    # the client confirms by phone before anything is moved in Simpro
    ok, approved, _ = await answer(deps, press("waiting-48217-2", "approved_by_phone"))
    assert ok.outcome == "done" and [c["id"] for c in approved] == ["approved-48217"]
    assert deps.ledger.get_approval(48217) == "approved"


async def test_the_new_dates_notice_marked_sent_posts_no_second_waiting_card() -> None:
    later = await moved_later()
    await notice_sent(later)
    await replied(later, "Could you come on the 11th of January instead?", "new_date")
    _, first, _ = await answer(later, press("reply-48217-1", "new_date", fields={"new_date": "2027-01-11"}))
    assert [c["id"] for c in first] == ["schedule-20421", "waiting-48217-2"]
    await run("48217:visit_moved:2027-01-11", later)
    result, cards, _ = await answer(later, press("visit_notice-48217", "good"))
    assert result.outcome == "done" and [c["id"] for c in cards] == ["visit_notice-48217"]


async def test_a_round_two_notice_marked_not_needed_posts_its_phone_only_waiting_card() -> None:
    deps = deps_at("08:45")
    await round_two_notice(deps)
    result, cards, _ = await answer(deps, press("visit_notice-48217", "not_needed", note="phoned"))
    assert result.outcome == "done"
    assert [c["id"] for c in cards] == ["visit_notice-48217", "waiting-48217-2"]
    assert buttons(cards[1]) == PHONE_ONLY
    ok, _, _ = await answer(deps, press("waiting-48217-2", "approved_by_phone"))
    assert ok.outcome == "done" and deps.ledger.get_approval(48217) == "approved"


async def test_an_ask_why_email_marked_not_needed_posts_a_waiting_card() -> None:
    deps = deps_at("08:45")
    await notice_sent(deps)
    await replied(deps, "No.", "not_approved")
    await answer(deps, press("reply-48217-1", "ask_why"))
    result, cards, _ = await answer(deps, press("ask_why-48217", "not_needed", note="phoned them"))
    assert result.outcome == "done"
    assert [c["id"] for c in cards] == ["ask_why-48217", "waiting-48217-1"]
    assert buttons(cards[1]) == EVERY_BUTTON
    ok, _, _ = await answer(deps, press("waiting-48217-1", "declined_by_phone", note="Not wanted"))
    assert ok.outcome == "needs_a_person" and deps.ledger.get_approval(48217) == "declined"


async def test_an_urgent_notice_marked_not_needed_posts_no_waiting_card() -> None:
    deps = deps_at("08:45")
    await run("48219:visit_notice", deps)
    _, cards, _ = await answer(deps, press("visit_notice-48219", "not_needed"))
    assert [c["id"] for c in cards] == ["visit_notice-48219"]
    assert deps.ledger.get_approval(48219) == "approved"


async def test_more_notice_leaves_no_half_started_round_when_the_save_fails() -> None:
    deps = deps_at("08:45")
    await notice_sent(deps)
    await replied(deps, "More notice please.", "more_notice")
    deps.ledger._conn.execute(
        "CREATE TRIGGER no_drafts BEFORE INSERT ON drafts BEGIN SELECT RAISE(ABORT, 'disk full'); END"
    )
    failed, _, _ = await answer(deps, press("reply-48217-1", "more_notice"))
    assert failed.outcome == "failed"
    assert deps.ledger.current_round(48217) == 1 and not deps.ledger.reply_answered(48217, 1)
    assert deps.ledger.latest_draft(48217, "visit_notice", 2) is None
    deps.ledger._conn.execute("DROP TRIGGER no_drafts")
    again, _, _ = await answer(deps, press("reply-48217-1", "more_notice"))
    assert again.outcome == "needs_a_person" and deps.ledger.current_round(48217) == 2
    new = deps.ledger.latest_draft(48217, "visit_notice", 2)
    assert new is not None and new.day == date(2027, 1, 11)


@pytest.mark.parametrize(
    ("button", "fields"), [("more_notice", None), ("new_date", {"new_date": "2027-01-20"})]
)
async def test_a_new_round_can_be_warned_about_again(button: str, fields: dict[str, str] | None) -> None:
    deps = deps_at("08:45")
    await notice_sent(deps)
    deps.ledger.claim(48217, "no_approval")  # staff were warned about the first notice
    await replied(deps, "Not that day, please.", "new_date")
    result, _, _ = await answer(deps, press("reply-48217-1", button, fields=fields))
    assert result.outcome in ("done", "needs_a_person"), result.why
    assert not deps.ledger.is_claimed(48217, "no_approval")


# ---- found in the Hub walk-through of 16 December 2026 ----


async def test_the_look_offers_visit_moved_only_when_a_notice_names_another_day() -> None:
    deps = await moved_later()
    assert "48217:visit_moved:2027-01-11" not in await find_with(deps)  # no notice: nothing to correct
    deps.ledger.save_draft(
        48217, "visit_notice", "Day: Monday 28 December 2026", True, [], day=date(2026, 12, 28)
    )
    assert "48217:visit_moved:2027-01-11" in await find_with(deps)
    deps.ledger.save_draft(
        48217, "visit_notice", "Day: Monday 11 January 2027", True, [], day=date(2027, 1, 11)
    )
    assert "48217:visit_moved:2027-01-11" not in await find_with(deps)  # the newest notice names the new day


async def test_the_look_offers_visit_moved_for_a_date_the_client_asked_for() -> None:
    deps = await moved_later()
    deps.ledger.save_draft(
        48217, "visit_notice", "Day: Monday 11 January 2027", True, [], day=date(2027, 1, 11)
    )
    deps.ledger.start_round(48217, "new_date")  # its new notice is still to come, whatever the last one named
    assert "48217:visit_moved:2027-01-11" in await find_with(deps)


async def test_the_look_offers_no_longer_on_the_way_only_after_an_on_the_way_draft() -> None:
    deps = deps_at("10:30")
    assert "48214:no_longer_on_the_way" not in await find_with(deps)
    deps.ledger.save_draft(48214, "on_the_way", "Hello", True, [])
    assert "48214:no_longer_on_the_way" in await find_with(deps)


@pytest.mark.parametrize("button", ["declined_by_phone", "declined"])
async def test_declining_after_a_new_date_replaces_the_open_proposal(button: str) -> None:
    deps = deps_at("08:45")
    await notice_sent(deps)
    await replied(deps, "Could you come another day?", "new_date")
    _, proposed, _ = await answer(deps, press("reply-48217-1", "new_date", fields={"new_date": "2027-01-11"}))
    if button == "declined":
        await replied(deps, "Please cancel.", "declined")
        pressed = press("reply-48217-2", "declined")
    else:
        pressed = press("waiting-48217-2", "declined_by_phone", note="moving out")
    _, cards, _ = await answer(deps, pressed)
    assert [c["id"] for c in cards] == ["declined-48217", proposed[0]["id"]]  # same id: the Hub replaces it
    stop = cards[1]
    assert stop["title"].startswith("Do not book: ") and stop["icon"] == "stopped" and not stop["actions"]
    assert stop["job"] == proposed[0]["job"]
    assert "declined" in facts_of(stop)["Why"]


async def test_declining_with_no_new_date_posts_only_the_email() -> None:
    deps = deps_at("08:45")
    await notice_sent(deps)
    _, cards, _ = await answer(deps, press("waiting-48217-1", "declined_by_phone", note="moving out"))
    assert [c["id"] for c in cards] == ["declined-48217"]
