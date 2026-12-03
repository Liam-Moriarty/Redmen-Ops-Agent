import base64
import json
import re
from typing import Any

from helpers import deps_at, run_crew, visit_at
from redadair_hub_agent import CrewResult
from redadair_hub_agent.app import _OUT, _Out

from redmen_ops import cards
from redmen_ops.cards import MISSING_ACTIONS, REVIEW_ACTIONS, field_notes_card
from redmen_ops.domain.job_ref import DraftKind, EventKind
from redmen_ops.guardrails.redact import contains_email, contains_phone
from redmen_ops.rules import load_rules
from redmen_ops.store.ledger import FieldNotes
from redmen_ops.watch.events import VisitEvent, detect_events

VISITS = (48213, 48216, 48220, 48221)
DEVELOPER_WORDS = ("schedule id", "json", "tool", "ledger", "fixture", "prompt", "traceback")


def collect() -> tuple[_Out, Any]:
    out = _Out()
    return out, _OUT.set(out)


async def build_all(schedule_id: int) -> list[dict[str, Any]]:
    visit = await visit_at(schedule_id)
    events = [e for e in await detect_events(deps_at("16:00")) if e.schedule_id == schedule_id]
    notes = FieldNotes(
        visit.work_note,
        visit.work_note_customer_visible,
        visit.photo_names,
        visit.technician_signed,
        visit.customer_signed,
        visit.form,
        visit.schedule.date_modified,
    )
    out, token = collect()
    try:
        cards.progress_card(visit, events, ["Check this"])
        for kind in DraftKind:
            cards.draft_card(visit, kind, 7, "Hello,\n\nThe draft text.", False, ["A problem"])
        cards.draft_card(visit, DraftKind.VISIT_NOTICE, 8, "Hello", True, [])
        cards.missing_card(visit, ["There is no work note."])
        field_notes_card(visit, notes)
        cards.stopped_card("Gone", "It may have been cancelled.", f"{schedule_id}:completed")
    finally:
        _OUT.reset(token)
    return out.cards


def dumped(all_cards: list[dict[str, Any]]) -> str:
    plain = [
        {**c, "files": [{**f, "b64": base64.b64decode(f["b64"]).decode()} for f in c["files"]]}
        for c in all_cards
    ]
    return json.dumps(plain)


async def test_no_card_ever_holds_contact_details() -> None:
    for sid in VISITS:
        text = dumped(await build_all(sid))
        assert not contains_email(text)
        assert not contains_phone(text)
        assert not re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", text)


async def test_the_kit_accepts_every_card_and_ids_have_a_fixed_shape() -> None:
    for sid in VISITS:
        for c in await build_all(sid):
            assert re.fullmatch(r"[a-z_]+-\d+", c["id"]), c["id"]


async def test_a_draft_card_carries_the_draft_as_a_text_file_and_three_buttons() -> None:
    visit = await visit_at(48213)
    out, token = collect()
    try:
        cards.draft_card(visit, DraftKind.ON_THE_WAY, 3, "Hello there", True, [])
        cards.draft_card(visit, DraftKind.VISIT_NOTICE, 4, "Hello", False, ["Too long"])
    finally:
        _OUT.reset(token)
    good, bad = out.cards
    assert good["id"] == "on_the_way-48213" and good["icon"] == "approve"
    assert good["files"][0]["name"] == "on-the-way-48213.txt"
    assert [a["decision"] for a in good["actions"]] == ["good", "changes", "not_needed"]
    assert good["note"] == "A draft only. Nothing is sent: staff send the email by hand."
    assert (
        bad["icon"] == "decide" and {"label": "To check", "value": "Too long", "tone": "warn"} in bad["facts"]
    )
    assert bad["title"].startswith("Visit notice to approve: ")


async def test_the_file_names_and_titles_of_every_kind() -> None:
    visit = await visit_at(48213)
    out, token = collect()
    try:
        for kind in DraftKind:
            cards.draft_card(visit, kind, 1, "x", True, [])
    finally:
        _OUT.reset(token)
    names = [c["files"][0]["name"] for c in out.cards]
    assert names == [
        "visit-notice-48213.txt",
        "on-the-way-48213.txt",
        "no-longer-on-the-way-48213.txt",
        "visit-moved-48213.txt",
        "service-report-48213.txt",
    ]
    assert out.cards[1]["title"].startswith('"On the way" email to approve: ')
    assert out.cards[4]["title"].startswith("Service report to approve: ")


def test_no_button_asks_for_an_approval_that_writes() -> None:
    assert not any(a.get("approve") for a in REVIEW_ACTIONS + MISSING_ACTIONS)


async def test_every_card_shows_the_rules_version() -> None:
    version = load_rules().version
    for c in await build_all(48213):
        if c["icon"] != "stopped":
            assert {"label": "Rules", "value": version, "tone": "muted"} in c["facts"], c["id"]


async def test_card_wording_has_no_developer_words() -> None:
    for sid in VISITS:
        shown = [{k: v for k, v in c.items() if k != "files"} for c in await build_all(sid)]
        text = json.dumps(shown).lower()
        for word in DEVELOPER_WORDS:
            assert word not in text, word


async def test_the_progress_card_lists_the_steps_in_time_order_with_plain_names() -> None:
    visit = await visit_at(48213)
    events = [e for e in await detect_events(deps_at("16:00")) if e.schedule_id == 48213]
    out, token = collect()
    try:
        cards.progress_card(visit, events, [])
    finally:
        _OUT.reset(token)
    (card,) = out.cards
    labels = [f["label"] for f in card["facts"]]
    assert labels[:5] == ["Site", "Day", "Technician", "Job", "Rules"]
    assert labels[5:] == ["Technician booked", "Set off", "Arrived", "Notes and signatures", "Completed"]
    assert card["id"] == "visit-48213" and card["icon"] == "info" and card["actions"] == []
    assert re.fullmatch(r"\d\d:\d\d", card["facts"][6]["value"])


async def test_a_moved_visit_shows_the_new_day() -> None:
    visit = await visit_at(48213)
    when = visit.schedule.date_modified
    moved = VisitEvent(EventKind.MOVED, 48213, when, when, visit.visit_day)
    out, token = collect()
    try:
        cards.progress_card(visit, [moved], [])
    finally:
        _OUT.reset(token)
    fact = out.cards[0]["facts"][-1]
    assert fact["label"] == "Visit moved" and re.search(r"\d{4}$", fact["value"])


async def test_the_missing_card() -> None:
    visit = await visit_at(48213)
    out, token = collect()
    try:
        cards.missing_card(visit, ["No work note."])
    finally:
        _OUT.reset(token)
    (card,) = out.cards
    assert card["id"] == "check-48213" and card["icon"] == "decide"
    assert {"label": "Missing", "value": "No work note.", "tone": "warn"} in card["facts"]
    assert [a["decision"] for a in card["actions"]] == ["finished", "return_visit"]


async def test_contact_details_in_a_title_or_fact_are_removed() -> None:
    out, token = collect()
    try:
        cards.stopped_card("Call jane@example.com", "Ring 0412 345 678", "1:completed")
    finally:
        _OUT.reset(token)
    text = json.dumps(out.cards)
    assert not contains_email(text) and not contains_phone(text)


async def test_run_crew_helper_returns_the_result_and_the_cards() -> None:
    async def one_card(job: Any) -> CrewResult:
        cards.stopped_card("A", "B", job.job)
        return CrewResult("done", "ok")

    result, collected = await run_crew(one_card, "1:completed", deps_at("16:00"), "x")
    assert result.outcome == "done" and len(collected) == 1
