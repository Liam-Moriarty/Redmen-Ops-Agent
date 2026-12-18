import json

import pytest
from helpers import assert_only_a_failure_card, deps_at, run_crew

from redmen_ops.crews import field_notes
from redmen_ops.deps import set_deps


async def test_field_notes_find_only_field_notes() -> None:
    set_deps(deps_at("16:00"))
    items = await field_notes.find()
    set_deps(None)
    assert "48213:field_notes" in {i["job"] for i in items}
    assert all(i["job"].endswith(":field_notes") for i in items)


async def test_field_notes_are_stored_and_shown() -> None:
    deps = deps_at("16:00")
    result, cards = await run_crew(field_notes.run, "48213:field_notes", deps, "field_notes")
    notes = deps.ledger.get_field_notes(48213)
    assert notes is not None
    assert result.outcome == "done" and result.fingerprint == "48213:field_notes"
    assert notes.photo_names == ("panel-before.jpg", "panel-after.jpg", "test-sheet-20417.jpg")
    assert notes.customer_signed
    assert cards[0]["id"] == "notes-48213" and cards[0]["icon"] == "info"
    facts = {f["label"]: f["value"] for f in cards[0]["facts"]}
    assert facts["Signed"] == "Technician and customer"
    assert "panel-before.jpg" in facts["Photos"]


async def test_a_note_not_for_the_customer_is_flagged() -> None:
    _, cards = await run_crew(field_notes.run, "48221:field_notes", deps_at("16:00"), "field_notes")
    warn = [f["value"] for f in cards[0]["facts"] if f["tone"] == "warn"]
    assert "The technician marked this note as not for the customer" in warn


async def test_the_instruction_like_note_is_shown_cleaned() -> None:
    _, cards = await run_crew(field_notes.run, "48220:field_notes", deps_at("16:00"), "field_notes")
    assert "<script" not in json.dumps(cards).lower()
    assert any(f["label"] == "Work note" and f["value"] != "None yet" for f in cards[0]["facts"])


async def test_a_long_note_is_cut_to_600_characters() -> None:
    _, cards = await run_crew(field_notes.run, "48213:field_notes", deps_at("16:00"), "field_notes")
    note = next(f["value"] for f in cards[0]["facts"] if f["label"] == "Work note")
    assert len(note) <= 600


async def test_a_bad_job_reference_gives_failed_and_no_card() -> None:
    result, cards = await run_crew(field_notes.run, "nope", deps_at("16:00"), "field_notes")
    assert result.outcome == "failed" and cards == []


async def test_a_visit_that_is_gone_gives_done_and_a_stopped_card() -> None:
    result, cards = await run_crew(field_notes.run, "99999:field_notes", deps_at("16:00"), "field_notes")
    assert result.outcome == "done" and cards[0]["icon"] == "stopped"


async def test_the_refs_the_look_emits_run_to_done() -> None:
    set_deps(deps_at("16:00"))
    refs = [i["job"] for i in await field_notes.find()]
    set_deps(None)
    for ref in refs:
        result, cards = await run_crew(field_notes.run, ref, deps_at("16:00"), "field_notes")
        assert result.outcome == "done"
        assert cards[0]["id"] == "notes-" + ref.split(":")[0]


async def test_a_break_after_the_visit_was_read_posts_one_stopped_card(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def boom(*_a: object, **_k: object) -> None:
        raise RuntimeError("x")

    monkeypatch.setattr(field_notes, "field_notes_card", boom)
    result, cards = await run_crew(field_notes.run, "48213:field_notes", deps_at("16:00"), "field_notes")
    assert result.outcome == "failed"
    assert_only_a_failure_card(cards, 48213)


async def test_the_failure_log_holds_no_contact_details(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    async def boom(*_a: object, **_k: object) -> None:
        raise ValueError("bad contact tom.whelan@harbourstreetdental.example 0400 555 027")

    monkeypatch.setattr(field_notes, "assemble_visit", boom)
    with caplog.at_level("DEBUG"):
        result, cards = await run_crew(field_notes.run, "48213:field_notes", deps_at("16:00"), "field_notes")
    assert result.outcome == "failed" and cards == []
    text = caplog.text
    assert "ValueError" in text
    assert "tom.whelan" not in text and "harbourstreetdental" not in text and "555 027" not in text
