import copy

import pytest

from redmen_ops.guardrails.redact import redact, redact_record
from redmen_ops.guardrails.untrusted import clean_text


@pytest.mark.parametrize(
    "raw",
    [
        "tom.whelan@harbourstreetdental.example",
        "0400 555 027",
        "0400555027",
        "0400-555-027",
        "0400.555.027",
        "+61 400 555 027",
        "+61400555027",
        "02 5550 0142",
        "(02) 5550 0142",
        "0255500142",
        "+61 2 5550 0142",
        "1300 123 456",
        "1800 123 456",
        "13 12 34",
        "1800123456",
    ],
)
def test_contact_details_are_removed(raw):
    out = redact(f"call {raw} today")
    assert raw not in out
    assert out.startswith("call [") and out.endswith("removed] today")


def test_email_and_phone_use_their_own_marks():
    assert redact("a@b.example") == "[email removed]"
    assert redact("0400 555 027") == "[phone removed]"


@pytest.mark.parametrize(
    "text",
    [
        "job 20417 on 2026-12-28 at 09:04",
        "starts 2026-12-28T09:04:00+11:00",
        "arrive 09:04 then leave 10:30",
        "work orders 48213 66120 915204 and 20417-31562",
        "schedule 48220 of job 20417",
        "12345678 is the eight digit number",
        "2026-12-13 12:34",
        "quantity 1500 and 2300 units",
        "",
    ],
)
def test_job_numbers_dates_and_times_are_kept(text):
    assert redact(text) == text


def test_redact_record_drops_contact_keys_at_any_depth():
    record = {
        "ID": 7,
        "Email": "x@y.example",
        "CellPhone": "0400 555 027",
        "WorkPhone": "02 5550 0142",
        "AltPhone": "1300 123 456",
        "Phone": "0400 555 027",
        "PrivateNotes": "secret",
        "Contacts": [
            {"Name": "Tom", "Email": "tom@x.example", "Note": "mail tom@x.example or 0400 555 027"},
            ("ring 0400 555 027", 5),
        ],
        "Inner": {"Deep": {"Phone": "1", "Text": "a@b.example"}},
        "Flag": True,
        "Count": 3,
        "Nothing": None,
    }
    before = copy.deepcopy(record)
    out = redact_record(record)
    assert record == before  # input untouched
    assert out == {
        "ID": 7,
        "Contacts": [
            {"Name": "Tom", "Note": "mail [email removed] or [phone removed]"},
            ("ring [phone removed]", 5),
        ],
        "Inner": {"Deep": {"Text": "[email removed]"}},
        "Flag": True,
        "Count": 3,
        "Nothing": None,
    }
    assert isinstance(out["Contacts"][1], tuple)


def test_key_names_are_matched_exactly():
    assert redact_record({"email": "kept", "Email": "gone"}) == {"email": "kept"}


def test_redact_record_leaves_other_types_alone():
    assert redact_record(5) == 5
    assert redact_record(None) is None
    assert redact_record(2.5) == 2.5


@pytest.mark.parametrize(
    "text",
    [
        "Mobile 0400 555 027: after hours",
        "ph 02 5550 0142: office",
        "Ph0400555027",
        "call0400 555 027now",
        "0400\N{NO-BREAK SPACE}555\N{NO-BREAK SPACE}027",
        "0400&nbsp;555&nbsp;027",
        "0400&#32;555&#32;027",
        "0400  555 027",
        "0400 - 555 - 027",
        "tom\N{ZERO WIDTH SPACE}@x.example",
        "tom@x\N{ZERO WIDTH SPACE}.example",
        "04\N{ZERO WIDTH SPACE}00 555 027",
        "\N{FULLWIDTH DIGIT ZERO}400 555 027",
    ],
)
def test_forms_that_clean_text_would_normalise_are_still_removed(text):
    out = redact(text)
    assert "555" not in out and "x.example" not in out and "5550" not in out


def test_clean_text_then_redact_removes_an_entity_separated_phone():
    note = "<p>Ring Tom on 0400&nbsp;555&nbsp;027 or tom&#64;x.example</p>"
    out = redact(clean_text(note))
    assert out == "Ring Tom on [phone removed] or [email removed]"


@pytest.mark.parametrize(
    "text",
    [
        "2026-04-15 915204",
        "on 2026-04-15 job 915204 done",
        "13.12.26",
        "13-12-26",
        "due 13.12.26 and 13-12-26",
        "2026.04.15 915204",
    ],
)
def test_dates_are_not_mistaken_for_phone_numbers(text):
    assert redact(text) == text
