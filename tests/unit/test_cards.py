import base64
import json
import re
from datetime import date
from typing import Any

from helpers import deps_at, run_crew, visit_at
from redadair_hub_agent import CrewResult
from redadair_hub_agent.app import _OUT, _Out

from redmen_ops import cards
from redmen_ops.cards import MISSING_ACTIONS, REVIEW_ACTIONS, field_notes_card
from redmen_ops.domain.job_ref import DraftKind, EventKind
from redmen_ops.drafting.reply_reader import Outcome, ReplyReading
from redmen_ops.guardrails.redact import contains_email, contains_phone
from redmen_ops.rules import load_rules
from redmen_ops.store.ledger import FieldNotes
from redmen_ops.watch.availability import Candidate, Proposal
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
            cards.draft_card(visit, kind, "Hello,\n\nThe draft text.", False, ["A problem"])
        cards.draft_card(visit, DraftKind.VISIT_NOTICE, "Hello", True, [])
        cards.missing_card(visit, ["There is no work note."])
        field_notes_card(visit, notes)
        cards.stopped_card("Gone", "It may have been cancelled.", f"{schedule_id}:completed")
        cards.info_card(visit, "Nothing drafted", "Call 0400 555 027 or write to tom@example.com")
        cards.closed_card(visit, DraftKind.VISIT_NOTICE, "Ready to send", "Next", "Send it by hand", "Hello")
        cards.closed_card(visit, DraftKind.VISIT_NOTICE, "Not needed", "Why", "tom@example.com 0400 555 027")
    finally:
        _OUT.reset(token)
    return out.cards


def dumped(all_cards: list[dict[str, Any]]) -> str:
    # The card id is made by the code (a random hex id when there is no visit) and can hold a run of digits
    # that looks like a phone number, so it is left out of the contact-details check.
    plain = [
        {
            **{k: v for k, v in c.items() if k != "id"},
            "files": [{**f, "b64": base64.b64decode(f["b64"]).decode()} for f in c["files"]],
        }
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
        cards.draft_card(visit, DraftKind.ON_THE_WAY, "Hello there", True, [])
        cards.draft_card(visit, DraftKind.VISIT_NOTICE, "Hello", False, ["Too long"])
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


async def test_every_kind_of_draft_card_says_it_is_a_draft_and_the_file_starts_with_the_text() -> None:
    visit = await visit_at(48213)
    out, token = collect()
    try:
        for kind in DraftKind:
            cards.draft_card(visit, kind, "To: [x]\nSubject: y", True, [])
    finally:
        _OUT.reset(token)
    assert len(out.cards) == len(DraftKind)
    for card in out.cards:
        assert card["note"] == "A draft only. Nothing is sent: staff send the email by hand."
        assert base64.b64decode(card["files"][0]["b64"]).decode().startswith("To: [")


async def test_the_file_names_and_titles_of_every_kind() -> None:
    visit = await visit_at(48213)
    out, token = collect()
    try:
        for kind in DraftKind:
            cards.draft_card(visit, kind, "x", True, [])
    finally:
        _OUT.reset(token)
    names = [c["files"][0]["name"] for c in out.cards]
    assert names == [
        "visit-notice-48213.txt",
        "on-the-way-48213.txt",
        "no-longer-on-the-way-48213.txt",
        "visit-moved-48213.txt",
        "service-report-48213.txt",
        "ask-why-48213.txt",
        "declined-48213.txt",
        "test-sheet-email-48213.txt",
    ]
    assert out.cards[1]["title"].startswith('"On the way" email to approve: ')
    assert out.cards[4]["title"].startswith("Service report to approve: ")
    assert out.cards[6]["title"].startswith("Email to the KAM and the CEA to approve: ")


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
    assert labels[:6] == ["Site", "Visit", "Day", "Technician", "Job", "Rules"]
    assert labels[6:] == ["Technician booked", "Set off", "Arrived", "Notes and signatures", "Completed"]
    assert card["id"] == "visit-48213" and card["icon"] == "info" and card["actions"] == []
    assert re.fullmatch(r"\d\d:\d\d", card["facts"][7]["value"])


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


DIRTY = "tom.whelan@harbourstreetdental.example and 0400 555 027"


def assert_clean(collected: list[dict[str, Any]]) -> str:
    text = dumped(collected)
    assert not contains_email(text) and not contains_phone(text)
    assert "harbourstreetdental" not in text and "555 027" not in text
    return text


async def dirty_visit() -> Any:
    from dataclasses import replace

    visit = await visit_at(48213)
    return replace(
        visit,
        site_name=f"Site {DIRTY}",
        contact_name=f"Tom {DIRTY}",
        work_note=f"Panel replaced. {DIRTY}. Left on.",
        job=visit.job.model_copy(update={"name": f"Job {DIRTY}"}),
    )


async def test_a_draft_text_with_contact_details_loses_them_but_keeps_the_rest() -> None:
    visit = await visit_at(48213)
    out, token = collect()
    try:
        cards.draft_card(visit, DraftKind.VISIT_NOTICE, f"Hello,\nCall {DIRTY} soon.\nThanks", True, [])
    finally:
        _OUT.reset(token)
    text = assert_clean(out.cards)
    assert "Hello," in text and "soon." in text and "Thanks" in text


async def test_a_problem_an_extra_fact_and_missing_sentences_are_redacted() -> None:
    visit = await visit_at(48213)
    out, token = collect()
    try:
        cards.draft_card(
            visit,
            DraftKind.SERVICE_REPORT,
            "x",
            False,
            [f"Problem {DIRTY}"],
            [{"label": f"Label {DIRTY}", "value": f"Value {DIRTY}"}],
        )
        cards.missing_card(visit, [f"Missing {DIRTY}"])
    finally:
        _OUT.reset(token)
    assert_clean(out.cards)


async def test_visit_data_with_contact_details_never_reaches_a_card() -> None:
    visit = await dirty_visit()
    notes = FieldNotes(
        visit.work_note, True, visit.photo_names, True, True, None, visit.schedule.date_modified
    )
    out, token = collect()
    try:
        cards.progress_card(visit, [], [])
        field_notes_card(visit, notes)
        cards.draft_card(visit, DraftKind.ON_THE_WAY, "x", True, [])
        cards.missing_card(visit, ["Nothing"])
    finally:
        _OUT.reset(token)
    assert_clean(out.cards)


async def test_a_button_label_with_contact_details_is_redacted() -> None:
    out, token = collect()
    try:
        cards._post(title="T", actions=[{"decision": "x", "label": f"Call {DIRTY}"}])
    finally:
        _OUT.reset(token)
    assert_clean(out.cards)


async def test_a_phone_number_straddling_the_cut_is_removed_not_halved() -> None:
    visit = await visit_at(48213)
    note = "a" * 595 + " 0400 555 027 and more"
    notes = FieldNotes(note, True, (), True, True, None, visit.schedule.date_modified)
    out, token = collect()
    try:
        field_notes_card(visit, notes)
    finally:
        _OUT.reset(token)
    value = next(f["value"] for f in out.cards[0]["facts"] if f["label"] == "Work note")
    assert len(value) <= 600
    assert "0400" not in value and "555" not in value and "027" not in value


async def test_the_info_card_has_a_why_and_no_buttons_or_file() -> None:
    visit = await visit_at(48213)
    out, token = collect()
    try:
        cards.info_card(visit, "No email", "Because 0400 555 027 said so")
    finally:
        _OUT.reset(token)
    c = out.cards[0]
    assert c["id"] == "info-48213" and c["icon"] == "info" and c["actions"] == [] and c["files"] == []
    why = next(f["value"] for f in c["facts"] if f["label"] == "Why")
    assert why.startswith("Because") and "0400" not in why


async def test_the_closed_card_reuses_the_draft_card_id_and_has_no_buttons() -> None:
    visit = await visit_at(48213)
    out, token = collect()
    try:
        cards.closed_card(visit, DraftKind.ON_THE_WAY, "Ready to send", "Next", "By hand", "Hello")
        cards.closed_card(visit, DraftKind.ON_THE_WAY, "Not needed", "Why", "No reason given")
    finally:
        _OUT.reset(token)
    with_file, without = out.cards
    assert with_file["id"] == "on_the_way-48213" and with_file["icon"] == "done"
    assert with_file["title"].startswith('Ready to send: "On the way" email: ')
    assert with_file["actions"] == [] and with_file["files"][0]["name"] == "on-the-way-48213.txt"
    assert (
        with_file["note"] == cards.SENT_NOTE and without["note"] == ""
    )  # only a good draft is still to send
    assert without["files"] == [] and without["actions"] == []


async def test_every_visit_card_is_labelled_with_the_job_number_and_shows_the_visit_number() -> None:
    # the Hub prints a card's label as "Job ...": it must be the Simpro job (20423), never the visit (48220)
    for card in await build_all(48220):
        if card["id"].startswith("stopped-"):  # made without the visit: see the next test
            assert card["job"] in ("", "20423")
            continue
        assert card["job"] == "20423", card["id"]
        facts = {f["label"]: f["value"] for f in card["facts"]}
        assert facts["Visit"] == "48220", card["id"]


def test_a_stopped_card_never_shows_a_visit_number_as_a_job() -> None:
    out, token = collect()
    try:
        cards.stopped_card("Could not finish: a site", "Why it stopped", "48220:visit_notice", 20423)
        cards.stopped_card("This visit is no longer booked", "It may have been moved.", "48220:assigned")
    finally:
        _OUT.reset(token)
    with_job, without = out.cards
    assert with_job["job"] == "20423" and with_job["id"] == "stopped-48220"
    assert without["job"] == "" and without["id"] == "stopped-48220"


def test_the_short_day_tells_the_visits_of_one_job_apart() -> None:
    # found on dev (11 Dec 2026): two visits of one job had the same card title
    from datetime import date

    assert cards.short_day(date(2024, 11, 20)) == "Wed 20 Nov"
    assert cards.short_day(date(2024, 11, 21)) != cards.short_day(date(2024, 11, 20))


async def test_every_visit_card_title_ends_with_the_visit_day() -> None:
    visit = await visit_at(48220)
    day = cards.short_day(visit.visit_day)
    titled = [c for c in await build_all(48220) if visit.site_name in c["title"]]
    assert titled
    for card in titled:
        assert card["title"].endswith(f", {day}"), card["title"]


def test_a_job_with_no_name_shows_only_the_site() -> None:
    # found on dev: a Simpro job with no name made the job board read "site: . where"
    assert cards.site_and_name("25 Example Street", "") == "25 Example Street"
    assert cards.site_and_name("25 Example Street", "  ") == "25 Example Street"
    assert cards.site_and_name("25 Example Street", "Monthly test") == "25 Example Street: Monthly test"


def test_an_empty_fact_is_left_off_the_card() -> None:
    # found on dev: a job with no name showed an empty "Job" row
    out, token = collect()
    try:
        cards._post(
            title="A card", card_id="info-1", job="1", facts=[cards._fact("Job", ""), cards._fact("Day", "x")]
        )
    finally:
        _OUT.reset(token)
    (card,) = out.cards
    assert [f["label"] for f in card["facts"]] == ["Day"]


def posted(build: Any) -> list[dict[str, Any]]:
    out, token = collect()
    try:
        build()
    finally:
        _OUT.reset(token)
    return out.cards


def shown(card: dict[str, Any]) -> dict[str, str]:
    return {f["label"]: f["value"] for f in card["facts"]}


async def test_the_waiting_card_has_the_round_in_its_id_and_one_fields_button() -> None:
    visit = await visit_at(48213)
    (card,) = posted(lambda: cards.waiting_card(visit, 2))
    assert card["id"] == "waiting-48213-2" and card["icon"] == "decide"
    assert card["title"].startswith("Waiting for the client: ")
    assert [a["decision"] for a in card["actions"]] == ["replied", "approved_by_phone", "declined_by_phone"]
    assert [a["label"] for a in card["actions"]] == [
        "Client replied",
        "Approved by phone",
        "Declined by phone",
    ]
    fields_buttons = [a for a in card["actions"] if a.get("input") == "fields"]
    assert len(fields_buttons) == 1 and fields_buttons[0]["decision"] == "replied"
    (field,) = fields_buttons[0]["fields"]
    assert field["key"] == "reply" and field["kind"] == "long" and field["required"] is True
    assert card["actions"][2]["input"] == "note" and "input" not in card["actions"][1]


async def test_a_phone_only_waiting_card_offers_only_the_phone_answers() -> None:
    visit = await visit_at(48213)
    (card,) = posted(lambda: cards.waiting_card(visit, 1, phone_only=True))
    assert card["id"] == "waiting-48213-1" and card["icon"] == "decide"
    assert [a["decision"] for a in card["actions"]] == ["approved_by_phone", "declined_by_phone"]
    assert shown(card)["Next"] == cards.WAITING_PHONE_NEXT
    assert not [a for a in card["actions"] if a.get("input") == "fields"]


async def test_a_waiting_card_for_a_date_the_client_asked_for_says_so() -> None:
    visit = await visit_at(48213)
    (card,) = posted(lambda: cards.waiting_card(visit, 2, asked_for=date(2027, 1, 20)))
    assert shown(card)["Date the client asked for"] == "Wednesday 20 January 2027"
    assert len(card["actions"]) == 3


async def test_the_reading_card_has_the_outcome_buttons_and_the_redacted_reply() -> None:
    visit = await visit_at(48213)
    reading = ReplyReading(Outcome.NEW_DATE, "Call tom@example.com on 0400 555 027", date(2027, 2, 3))
    (card,) = posted(
        lambda: cards.reading_card(visit, 1, reading, "Please ring 0400 555 027 or tom@example.com")
    )
    assert card["id"] == "reply-48213-1"
    assert [a["decision"] for a in card["actions"]] == [
        "approved",
        "ask_why",
        "declined",
        "new_date",
        "more_notice",
        "not_clear",
    ]
    assert [a["label"] for a in card["actions"]][1] == "Not approved, ask why"
    assert [a["label"] for a in card["actions"]][3] == "Different date"
    (button,) = [a for a in card["actions"] if a.get("input") == "fields"]
    (field,) = button["fields"]
    assert (
        field["key"] == "new_date"
        and field["kind"] == "date"
        and "Wednesday 3 February 2027" in field["hint"]
    )
    facts_ = shown(card)
    assert facts_["Crew's reading"] == "Asked for a different date"
    assert facts_["Date asked for"] == "Wednesday 3 February 2027"
    (file,) = card["files"]
    assert file["name"] == "client-reply.txt"
    text = base64.b64decode(file["b64"]).decode()
    assert not contains_email(text) and not contains_phone(text)
    blob = json.dumps([card["title"], card["facts"], card["note"]])
    assert not contains_email(blob) and not contains_phone(blob)


async def test_the_reading_card_without_a_date_or_reason() -> None:
    visit = await visit_at(48213)
    reading = ReplyReading(Outcome.NOT_APPROVED, None, None)
    (card,) = posted(lambda: cards.reading_card(visit, 1, reading, "No."))
    assert shown(card)["Crew's reading"] == "Not approved (no reason given)"
    assert "Reason given" not in shown(card) and "Date asked for" not in shown(card)
    (button,) = [a for a in card["actions"] if a.get("input") == "fields"]
    assert button["fields"][0]["hint"] == "Pick the date the client asked for"


async def test_the_approved_and_no_approval_cards() -> None:
    visit = await visit_at(48213)
    approved, none = posted(lambda: (cards.approved_card(visit), cards.no_approval_card(visit)))
    assert approved["id"] == "approved-48213" and approved["icon"] == "done"
    assert approved["title"].startswith("Approved: lock the job in Simpro")
    assert (
        shown(approved)["Next"]
        == "Lock the job and add the parking, access instructions and material location."
    )
    assert none["id"] == "no-approval-48213" and none["icon"] == "stopped"
    assert none["title"].startswith("No approval yet: ")
    assert shown(none)["Why"].startswith("No approval from the client yet. The approved process")


async def test_the_call_ahead_card_quotes_the_request_and_tells_the_technician_to_call() -> None:
    visit = await visit_at(48213)
    (card,) = posted(lambda: cards.call_ahead_card(visit, "Please call 30 minutes before arriving"))
    assert card["id"] == "call-48213" and card["actions"] == []
    facts_ = shown(card)
    assert facts_["Why"] == "The client asked for a call before the visit."
    assert facts_["Call request in the notes"] == "Please call 30 minutes before arriving"
    assert facts_["Next"] == "The technician should call the client before going."
    assert "too late" not in json.dumps(card).lower()


async def _job_and_site() -> Any:
    deps = deps_at("07:00")
    visit = await visit_at(48213)
    return visit.job, visit.site_name, deps


async def test_the_schedule_card_says_what_was_and_was_not_checked() -> None:
    job, site, _ = await _job_and_site()
    day = date(2027, 1, 11)
    prop = Proposal(job.id, day, (Candidate(1, "A Tech", 0.0),), qualifications_checked=True)
    (card,) = posted(lambda: cards.schedule_card(job, site, prop))
    facts_ = shown(card)
    assert facts_["Skills, certificate and licence"] == "checked"
    assert facts_["Not checked yet"] == "Tools and gear"
    prop = Proposal(job.id, day, (Candidate(1, "A Tech", 0.0),))
    (card,) = posted(lambda: cards.schedule_card(job, site, prop))
    assert shown(card)["Skills, certificate and licence"] == "not checked (no list)"
    prop = Proposal(
        job.id, day, (Candidate(1, "A Tech", 0.0),), qualifications_checked=True, gear_checked=True
    )
    (card,) = posted(lambda: cards.schedule_card(job, site, prop))
    assert "Not checked yet" not in shown(card)


async def test_the_schedule_card_by_hand_when_nobody_qualifies() -> None:
    job, site, _ = await _job_and_site()
    prop = Proposal(
        job.id,
        None,
        (),
        qualifications_checked=True,
        nobody_qualifies=True,
        required=("Fire detection", "Licence X"),
    )
    (card,) = posted(lambda: cards.schedule_card(job, site, prop))
    assert card["title"] == "Schedule this job by hand"
    facts_ = shown(card)
    assert facts_["Why"].startswith("No technician has the skills, certificate or licence for this job")
    assert facts_["Looked for"] == "Fire detection, Licence X"
    assert "Proposed day" not in facts_


async def test_a_reschedule_card_says_the_client_asked_for_the_date() -> None:
    job, site, _ = await _job_and_site()
    prop = Proposal(job.id, date(2027, 1, 11), (Candidate(1, "A Tech", 0.0),), qualifications_checked=True)
    (card,) = posted(lambda: cards.schedule_card(job, site, prop, asked_for=date(2027, 1, 11)))
    assert "For a new date the client asked for" in shown(card)
    (plain,) = posted(lambda: cards.schedule_card(job, site, prop))
    assert "For a new date the client asked for" not in shown(plain)


async def test_the_waiting_card_says_which_box_goes_with_which_button() -> None:
    # Hub check, 16 Dec 2026: the phone reason was typed in the reply box, so "Declined by phone" stayed grey
    visit = await visit_at(48213)
    full, phone = posted(
        lambda: (cards.waiting_card(visit, 1), cards.waiting_card(visit, 1, phone_only=True))
    )
    for card in (full, phone):
        assert (
            'type the reason in the box "What, word for word" before you press Declined by phone'
            in card["note"]
        )
    assert "paste it in the box" in full["note"] and "paste" not in phone["note"]
