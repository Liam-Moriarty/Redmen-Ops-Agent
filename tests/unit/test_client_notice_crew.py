import asyncio
import base64
import json
import logging
from collections.abc import Iterator
from datetime import date
from typing import Any

import pytest
from helpers import assert_only_a_failure_card, deps_at, run_crew, run_decision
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
    # 48213 is today: too late for a notice, so a call card; 48217 moved to 11 Jan: its notice is due now
    assert "48213:call_ahead" in jobs and "48213:on_the_way" in jobs and "48213:visit_notice" not in jobs
    assert "48217:visit_notice" in jobs and "48217:visit_moved:2027-01-11" in jobs
    assert "48214:no_longer_on_the_way" in jobs
    assert all(j.split(":")[1] in {*client_notice.KINDS, "call_ahead"} for j in jobs)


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
    (card,) = cards
    assert card["id"] == "no-email-48224" and card["icon"] == "decide" and card["actions"] == []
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
    c = cards[-1]
    assert c["id"] == "visit_notice-48217" and c["icon"] == "done" and c["actions"] == []
    assert c["title"].startswith("Approved: Visit notice: ")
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
    c = cards[-1]
    assert c["id"] == "visit_notice-48217" and c["files"] == [] and c["actions"] == []
    assert c["title"].startswith("Not needed: Visit notice: ")
    assert "0400" not in facts_of(c)["Why"] and facts_of(c)["Why"].startswith("Client rang")


async def test_not_needed_with_no_note_says_so() -> None:
    deps = deps_at("08:45")
    await draft_notice(deps)
    _, cards = await run_decision(
        client_notice.on_decision, decision("48217:visit_notice", "not_needed"), deps
    )
    assert facts_of(cards[-1])["Why"] == "No reason given"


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
    # 48217: job issued 20 Nov, visit 11 Jan, first seen booked today: worked out from today (rule 1)
    jobs = await find_with(deps_at("08:45"))
    assert "48217:visit_notice" in jobs and "48217:call_ahead" not in jobs


async def test_find_gives_a_call_card_for_a_same_day_visit() -> None:
    jobs = await find_with(deps_at("07:00"))
    assert "48213:call_ahead" in jobs and "48213:visit_notice" not in jobs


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
        )

    # 48223 is on 12 Jan: 29 days away on 14 Dec (wait), 28 days away on 15 Dec (its notice is due)
    assert not any(j.startswith("48223:") for j in await find_with(on(date(2026, 12, 14))))
    assert "48223:visit_notice" in await find_with(on(date(2026, 12, 15)))


async def test_a_no_notices_line_stops_the_draft_and_shows_the_line() -> None:
    deps = deps_at("08:45")
    result, cards = await run("48223:visit_notice", deps)
    assert result.outcome == "done" and "no notices" in result.why
    (card,) = cards
    assert card["id"] == "no-notices-48223" and card["icon"] == "decide" and card["files"] == []
    assert card["title"] == "No notice email: Marrickville Mills - 17 Mills Lane, Tue 12 Jan"
    shown = facts_of(card)
    assert shown["Why"] == "The client asked for no notices."
    assert shown["Found in the notes"] == "The client has asked for no notices before visits"
    assert [a["decision"] for a in card["actions"]] == ["draft_anyway"]
    assert card["actions"][0]["label"] == "Draft the notice anyway"
    assert deps.ledger.latest_draft(48223, "visit_notice") is None
    again, more = await run("48223:visit_notice", deps)
    assert again.outcome == "done" and more == []


async def test_draft_the_notice_anyway_drafts_it() -> None:
    deps = deps_at("08:45")
    await run("48223:visit_notice", deps)
    d = Decision(
        crew="client_notice",
        job="48223:visit_notice",
        card="no-notices-48223",
        decision="draft_anyway",
        value={},
        who={"name": "Jane Doe"},
        approved=False,
    )
    result, cards = await run_decision(client_notice.on_decision, d, deps)
    assert result.outcome == "needs_a_person"
    assert cards[-1]["id"] == "visit_notice-48223" and cards[-1]["files"]
    assert deps.ledger.latest_draft(48223, "visit_notice") is not None
    again, more = await run_decision(client_notice.on_decision, d, deps)
    assert again.outcome == "done" and more == []


async def test_another_button_on_the_no_notices_card_drafts_nothing() -> None:
    deps = deps_at("08:45")
    await run("48223:visit_notice", deps)
    d = Decision("client_notice", "48223:visit_notice", "no-notices-48223", "ok", {}, {"name": "x"}, False)
    result, cards = await run_decision(client_notice.on_decision, d, deps)
    assert result.outcome == "done" and cards == []
    assert deps.ledger.latest_draft(48223, "visit_notice") is None


async def test_the_call_card_quotes_the_call_request() -> None:
    result, cards = await run("48214:call_ahead", deps_at("07:00"))
    assert result.outcome == "done"
    (card,) = cards
    assert card["id"] == "call-48214" and card["icon"] == "info" and card["actions"] == []
    assert card["title"] == "Call before going: Kellett Plumbing Supplies - 22 Bourke Road, Mon 28 Dec"
    shown = facts_of(card)
    assert shown["Why"] == "It is too late for a notice email."
    assert shown["Next"] == "The technician or the OSA should call the client before going."
    assert shown["Call request in the notes"] == "Please call the site contact 30 minutes before arrival"


async def test_the_call_card_says_none_found() -> None:
    _, (card,) = await run("48216:call_ahead", deps_at("07:00"))
    assert facts_of(card)["Call request in the notes"] == "None found"


async def test_a_call_card_is_posted_once() -> None:
    deps = deps_at("07:00")
    await run("48216:call_ahead", deps)
    again, more = await run("48216:call_earlier", deps)
    assert again.outcome == "done" and more == []
    late, none = await run("48216:visit_notice", deps)  # the notice item turns into the same call card
    assert late.outcome == "done" and none == []


async def test_a_visit_notice_item_that_is_now_too_late_gives_the_call_card() -> None:
    result, cards = await run("48216:visit_notice", deps_at("07:00"))
    assert result.outcome == "done" and [c["id"] for c in cards] == ["call-48216"]


async def test_a_moved_visit_with_no_notice_gets_no_email() -> None:
    first = deps_at("07:00")
    await detect_events(first)
    later = deps_at("10:30", ledger=first.ledger)
    result, cards = await run("48217:visit_moved:2027-01-11", later)
    assert result.outcome == "done" and cards == []
    assert result.why == 'No "visit moved" email: the client was never sent a notice for this visit.'


async def test_an_opted_out_client_gets_no_on_the_way_email() -> None:
    result, cards = await run("48223:on_the_way", deps_at("08:45"))
    assert result.outcome == "done" and cards == []
    assert result.why == "No email: the client asked for no notices."
