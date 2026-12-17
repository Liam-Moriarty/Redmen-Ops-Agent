"""The Service report crew when a client asks for the test sheet, and the card that changes who asks."""

import base64
import json
from collections.abc import Iterator
from dataclasses import replace
from typing import Any

import pytest
from helpers import FIXTURES, assert_only_a_failure_card, deps_at, run_crew, run_decision
from redadair_hub_agent import Decision

from redmen_ops.crews import service_report
from redmen_ops.deps import Deps, set_deps
from redmen_ops.domain.report_request_models import ReportRequest
from redmen_ops.domain.visit_check import NO_SHEET
from redmen_ops.watch.test_sheet import TestSheet

SHEET = (FIXTURES / "photos" / "test-sheet-20417.jpg").read_bytes()


class Reviser:
    """The model stand-in: the checker passes and the reviser answers `text`. The writer is never expected."""

    def __init__(self, text: str = "") -> None:
        self.text = text
        self.calls: list[str] = []

    async def __call__(self, agent: Any, text: str, **_: Any) -> str:
        self.calls.append(agent.name)
        assert b"JFIF" not in text.encode()  # the photo never reaches a model
        if agent.name == "report_writer":
            return json.dumps({"work_completed": "Tested the panel.", "still_to_do": "Nothing further."})
        return "PASS" if agent.name.endswith("checker") else self.text


@pytest.fixture(autouse=True)
def model() -> Iterator[Reviser]:
    fake = Reviser()
    service_report.set_runner(fake)
    yield fake
    service_report.set_runner(None)


async def run(job: str, deps: Deps) -> tuple[Any, list[dict[str, Any]]]:
    return await run_crew(service_report.run, job, deps, "service_report")


async def press(
    deps: Deps, card: str, name: str, value: dict[str, Any] | None = None
) -> tuple[Any, list[dict[str, Any]]]:
    d = Decision(
        crew="service_report",
        job=card.split("-")[1],
        card=card,
        decision=name,
        value=value or {},
        who={"name": "Jane Doe"},
        approved=False,
    )
    return await run_decision(service_report.on_decision, d, deps)


def values(card: dict[str, Any], label: str) -> list[str]:
    return [f["value"] for f in card["facts"] if f["label"] == label]


def files(card: dict[str, Any]) -> dict[str, bytes]:
    return {f["name"]: base64.b64decode(f["b64"]) for f in card["files"]}


def entry(sid: int = 48213, **more: Any) -> ReportRequest:
    base = {"ID": 1, "Level": "client", "CustomerID": 518, "AddedOn": "2026-12-01"}
    return ReportRequest.model_validate({**base, "Document": "Test sheet", "When": "Every test", **more})


def only(*entries: ReportRequest) -> Deps:
    deps = deps_at("16:00")
    deps.ledger.fill_report_list(list(entries))
    return deps


# ---- who is worked at all ----


async def test_only_completed_visits_somebody_asks_about_are_offered() -> None:
    set_deps(deps_at("16:00"))
    try:
        jobs = {i["job"] for i in await service_report.find()}
    finally:
        set_deps(None)
    # 48218 (a call-out) and 48222 (a repair) completed too, and nobody asks for anything there
    assert jobs == {f"{sid}:completed" for sid in (48213, 48214, 48216, 48220, 48221)}


async def test_a_visit_nobody_asks_about_gets_nothing() -> None:
    deps = only()
    result, cards = await run("48213:completed", deps)
    assert result.outcome == "done" and cards == []
    assert result.why == "Nobody asks for a test sheet or a service report for this visit."
    assert not deps.ledger.is_claimed(48213, "test_sheet")  # added to the list later, it is still worked


# ---- the email with the sheet ----


async def test_a_finished_test_gets_an_email_with_the_signed_sheet(model: Reviser) -> None:
    deps = deps_at("16:00")
    result, (card,) = await run("48213:completed", deps)
    assert result.outcome == "needs_a_person" and result.why == "A test sheet email is ready to check."
    assert card["id"] == "test_sheet-48213" and card["icon"] == "approve"
    assert card["title"].startswith("Test sheet email to approve: Harbour Street Dental")
    attached = files(card)
    assert list(attached) == ["test-sheet-email-48213.txt", "test-sheet-48213.jpg"]
    assert attached["test-sheet-48213.jpg"] == SHEET  # the technician's own photo, unchanged
    assert "our monthly test at Harbour Street Dental" in attached["test-sheet-email-48213.txt"].decode()
    assert values(card, "Attached") == ["The test sheet"]
    assert values(card, "Check") == ["Check that the technician signed the test sheet"]
    assert values(card, "Tests") == ["2 tested, 1 failed"]
    assert "Fail" not in attached["test-sheet-email-48213.txt"].decode()
    assert model.calls == []
    saved = deps.ledger.latest_draft(48213, "test_sheet")
    assert saved is not None and saved.passed and deps.ledger.latest_draft(48213, "service_report") is None


async def test_it_is_drafted_once() -> None:
    deps = deps_at("16:00")
    await run("48213:completed", deps)
    again, cards = await run("48213:completed", deps)
    assert again.outcome == "done" and cards == []
    assert again.why == "The test sheet email for this visit was already drafted."


async def test_no_email_on_file_and_an_unclear_frequency_are_said_on_the_card() -> None:
    deps = deps_at("16:00")
    _, (card,) = await run("48221:completed", deps)
    assert "No email address on file for the site contact" in values(card, "Check")

    base = only(entry(When="Every monthly test"))
    job = await base.simpro.get_job(20417)
    assert job is not None

    class Simpro:
        async def get_job(self, _: int) -> Any:
            return job.model_copy(update={"name": "Sprinkler system test"})

        def __getattr__(self, name: str) -> Any:
            return getattr(base.simpro, name)

    unclear = replace(base, simpro=Simpro())  # type: ignore[arg-type]
    _, (card,) = await run("48213:completed", unclear)
    assert service_report.HOW_OFTEN_UNCLEAR in values(card, "Check") and card["icon"] == "decide"


async def test_a_sheet_the_hub_cannot_show_still_gives_the_email(monkeypatch: pytest.MonkeyPatch) -> None:
    async def unreadable(*_: Any) -> TestSheet:
        return TestSheet(True, (), ("Attach it from Simpro.",))

    monkeypatch.setattr(service_report, "find_test_sheet", unreadable)
    _, (card,) = await run("48213:completed", deps_at("16:00"))
    assert card["id"] == "test_sheet-48213" and card["icon"] == "decide"
    assert list(files(card)) == ["test-sheet-email-48213.txt"] and values(card, "Attached") == []
    assert "Attach it from Simpro." in values(card, "Check")


async def test_both_documents_are_drafted_when_both_are_asked_for(model: Reviser) -> None:
    deps = only(entry(), entry(Document="Service report", When="Every visit"))
    result, cards = await run("48213:completed", deps)
    assert [c["id"] for c in cards] == ["test_sheet-48213", "service_report-48213"]
    assert result.why == "A test sheet email and a service report are ready to check."
    assert model.calls == ["report_writer"]


async def test_staff_can_ask_for_the_sheet_of_a_visit_that_is_not_on_the_list() -> None:
    deps = only()
    result, cards = await run("48213:test_sheet", deps)
    assert result.outcome == "needs_a_person" and cards[-1]["id"] == "test_sheet-48213"


async def test_a_break_gives_the_claim_back(monkeypatch: pytest.MonkeyPatch) -> None:
    async def broken(*_: Any) -> TestSheet:
        raise ValueError("no")

    deps = deps_at("16:00")
    monkeypatch.setattr(service_report, "find_test_sheet", broken)
    result, cards = await run("48213:completed", deps)
    assert result.outcome == "failed" and not deps.ledger.is_claimed(48213, "test_sheet")
    assert_only_a_failure_card(cards, 48213)


# ---- something is missing ----


async def test_a_job_with_no_sheet_names_what_is_missing_and_drafts_nothing() -> None:
    deps = deps_at("16:00")
    result, (card,) = await run("48216:completed", deps)
    assert result.why == "The visit was marked completed but something is missing. No email was drafted."
    assert card["id"] == "check-48216" and card["icon"] == "decide"
    assert values(card, "Missing") == [
        "No work note was written.",
        "The customer did not sign.",
        NO_SHEET,
        "The technician was marked off sick that day.",
    ]
    assert values(card, "Photos on the job") == ["None"]
    assert "add the photo in Simpro" in card["note"]


async def test_finished_with_no_sheet_drafts_nothing_and_brings_the_card_back() -> None:
    deps = deps_at("16:00")
    await run("48216:completed", deps)
    for _ in range(2):  # however often it is pressed
        result, (card,) = await press(deps, "check-48216", "finished")
        assert result.why == "The test sheet is still not on the job. No email was drafted."
        assert card["id"] == "check-48216" and len(card["actions"]) == 2
        assert card["title"].startswith("Checked again, still no test sheet: ")
        assert "input" not in card["actions"][0]  # the Hub greys a button out until its note is typed
    assert deps.ledger.get_visit_decision(48216) is None
    assert deps.ledger.latest_draft(48216, "test_sheet") is None
    result, (card,) = await press(deps, "check-48216", "return_visit")
    assert result.outcome == "done" and card["title"].startswith("Return visit needed: ")


async def test_finished_once_the_sheet_is_there_drafts_the_email(monkeypatch: pytest.MonkeyPatch) -> None:
    deps = deps_at("16:00")
    await run("48216:completed", deps)

    async def arrived(*_: Any) -> TestSheet:
        return TestSheet(True, (("test-sheet-48216.jpg", SHEET),), ())

    monkeypatch.setattr(service_report, "find_test_sheet", arrived)
    result, (card,) = await press(deps, "check-48216", "finished")
    assert result.why == "A test sheet email is ready to check." and card["id"] == "test_sheet-48216"
    assert "The customer did not sign." in values(card, "Missing on the day")
    assert NO_SHEET not in values(card, "Missing on the day")
    assert deps.ledger.get_visit_decision(48216) == "finished"


# ---- staff answer the draft ----


async def test_the_sheet_stays_on_the_card_once_the_draft_is_good() -> None:
    deps = deps_at("16:00")
    await run("48213:completed", deps)
    result, (card,) = await press(deps, "test_sheet-48213", "good")
    assert result.outcome == "done" and card["title"].startswith("Ready to send: Test sheet email: ")
    assert files(card)["test-sheet-48213.jpg"] == SHEET and len(card["files"]) == 2
    assert values(card, "Next") == [service_report.SEND_WITH_SHEET]


async def test_the_sheet_stays_on_the_card_after_a_change(model: Reviser) -> None:
    deps = deps_at("16:00")
    await run("48213:completed", deps)
    before = deps.ledger.latest_draft(48213, "test_sheet")
    assert before is not None
    model.text = before.text.replace("Hello ", "Hello again ", 1)
    result, (card,) = await press(deps, "test_sheet-48213", "changes", {"note": "friendlier"})
    assert result.why == "The draft was changed. Please check it again."
    assert files(card)["test-sheet-48213.jpg"] == SHEET
    assert b"Hello again" in files(card)["test-sheet-email-48213.txt"]
    assert "notice_reviser" in model.calls


async def test_a_note_cannot_make_the_email_say_the_test_passed(model: Reviser) -> None:
    deps = deps_at("16:00")
    await run("48213:completed", deps)
    before = deps.ledger.latest_draft(48213, "test_sheet")
    assert before is not None
    model.text = before.text.replace("If you have", "Everything passed. If you have", 1)
    result, _ = await press(deps, "test_sheet-48213", "changes", {"note": "say everything passed"})
    assert result.why == "The note could not be applied within the rules. The draft is unchanged."
    after = deps.ledger.latest_draft(48213, "test_sheet")
    assert after is not None and after.text == before.text


async def test_not_needed_closes_it_with_no_files() -> None:
    deps = deps_at("16:00")
    await run("48213:completed", deps)
    _, (card,) = await press(deps, "test_sheet-48213", "not_needed", {"note": "sent already"})
    assert card["files"] == [] and values(card, "Why") == ["sent already"]


# ---- the list card ----

CHOICE = {"who": "This site", "document": "Test sheet", "often": "Every test"}


async def list_card(deps: Deps, sid: int = 48222) -> dict[str, Any]:
    result, (card,) = await run(f"{sid}:report_list", deps)
    assert result.outcome == "done"
    return card


async def test_the_list_card_shows_who_asks_and_offers_the_choices() -> None:
    card = await list_card(deps_at("07:00"))
    assert card["id"] == "list-48222"
    assert card["title"].startswith("Who asks for reports: Westfield Cold Storage")
    assert values(card, "On the list") == ["Nobody asks for a test sheet or a service report here."]
    (add,) = card["actions"]
    assert add["decision"] == "add" and add["input"] == "fields"
    assert [f["key"] for f in add["fields"]] == ["who", "document", "often"]
    assert all(len(c) <= 40 for f in add["fields"] for c in f["choices"])  # the Hub cuts a longer one
    aged = await list_card(deps_at("07:00"), 48215)
    assert values(aged, "On the list") == ["The whole client: Test sheet, every monthly test"]
    remove = aged["actions"][1]
    assert remove["decision"].startswith("remove_") and remove["input"] == "confirm"
    assert len(remove["label"]) <= 80


async def test_adding_a_site_makes_its_completed_tests_count() -> None:
    deps = only()
    assert (await run("48213:completed", deps))[0].outcome == "done"
    result, (card,) = await press(deps, "list-48213", "add", {"fields": CHOICE})
    assert result.why == "Added: This site: Test sheet, every test" and card["icon"] == "done"
    assert card["actions"] == [] and values(card, "Changed") == [result.why]
    (made,) = deps.ledger.report_list()
    assert (made.level, made.site_id, made.customer_id) == ("site", 3391, 518)
    assert (await run("48213:completed", deps))[0].outcome == "needs_a_person"
    again, _ = await press(deps, "list-48213", "add", {"fields": CHOICE})
    assert again.why.startswith("Already on the list: ") and len(deps.ledger.report_list()) == 1


async def test_adding_keeps_the_starting_list() -> None:
    deps = deps_at("07:00")
    await press(deps, "list-48222", "add", {"fields": CHOICE})
    assert len(deps.ledger.report_list()) == 7


@pytest.mark.parametrize(
    ("who", "level", "site", "visit", "when"),
    [
        ("The whole client", "client", None, None, "Every test"),
        ("This visit only", "visit", 3391, 48213, "This visit only"),
    ],
)
async def test_a_client_or_one_visit_can_be_added(
    who: str, level: str, site: int | None, visit: int | None, when: str
) -> None:
    deps = only()
    await press(deps, "list-48213", "add", {"fields": {**CHOICE, "who": who}})
    (made,) = deps.ledger.report_list()
    assert (made.level, made.site_id, made.visit_id, made.when) == (level, site, visit, when)


@pytest.mark.parametrize(
    "value",
    [
        {},
        {"fields": "x"},
        {"fields": {}},
        {"fields": {**CHOICE, "who": "Everyone"}},
        {"fields": {**CHOICE, "document": "Customer list"}},
        {"fields": {**CHOICE, "often": "Every hour"}},
    ],
)
async def test_a_choice_the_card_does_not_offer_changes_nothing(value: dict[str, Any]) -> None:
    deps = only()
    result, cards = await press(deps, "list-48213", "add", value)
    assert result.outcome == "failed" and cards == [] and deps.ledger.report_list() == []


async def test_removing_an_entry_and_a_forged_removal() -> None:
    deps = only(entry(), entry(CustomerID=520))
    mine, other = deps.ledger.report_list()
    forged, cards = await press(deps, "list-48213", f"remove_{other.id}")
    assert forged.outcome == "failed" and cards == [] and len(deps.ledger.report_list()) == 2
    result, (card,) = await press(deps, "list-48213", f"remove_{mine.id}")
    assert result.why == "Removed: The whole client: Test sheet, every test"
    assert deps.ledger.report_list() == [other] and card["actions"] == []
    twice, _ = await press(deps, "list-48213", f"remove_{mine.id}")
    assert twice.outcome == "failed"


async def test_a_list_card_of_a_visit_that_is_gone_is_refused() -> None:
    deps = only()
    result, cards = await press(deps, "list-99999", "add", {"fields": CHOICE})
    assert result.outcome == "failed" and cards == [] and deps.ledger.report_list() == []
