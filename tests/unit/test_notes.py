from dataclasses import replace

from helpers import visit_at

from redmen_ops.rules import load_rules
from redmen_ops.watch.assemble import safe_text
from redmen_ops.watch.notes import call_request_line, find_line, no_notice_line

RULES = load_rules().notice


def test_a_no_notice_line_is_found_in_a_longer_sentence_any_case() -> None:
    texts = ["Report to reception. The client wants NO NOTICES before visits. Park at rear."]
    assert find_line(texts, RULES.no_notice_phrases, 200) == "The client wants NO NOTICES before visits"


async def test_the_job_description_is_read_after_the_site_notes() -> None:
    visit = await visit_at(48213, "07:00")
    job = visit.job.model_copy(update={"description": "Attendance details. Please call before arriving"})
    plain = replace(visit, access_notes="Sign in at the front desk.", job=job)
    assert call_request_line(plain, RULES) == "Please call before arriving"
    assert no_notice_line(plain, RULES) is None


async def test_the_site_notes_come_first() -> None:
    visit = await visit_at(48213, "07:00")
    job = visit.job.model_copy(update={"description": "Ring before you come."})
    both = replace(visit, access_notes="Call ahead on arrival.", job=job)
    assert call_request_line(both, RULES) == "Call ahead on arrival"


def test_nothing_found_gives_none() -> None:
    assert find_line(["Park at the rear.", ""], RULES.no_notice_phrases, 200) is None
    assert find_line([], RULES.call_request_phrases, 200) is None


def test_a_long_line_is_cut_to_the_limit() -> None:
    sentence = "The client wants no notices " + "x" * 400
    got = find_line([sentence], RULES.no_notice_phrases, 200)
    assert got is not None and len(got) == 200 and got.endswith("…")


def test_text_split_by_tags_still_matches() -> None:
    cleaned = safe_text("<p>No</p><p>notices please</p>")
    assert find_line([cleaned], RULES.no_notice_phrases, 200) == "No notices please"


def test_line_breaks_end_a_line_too() -> None:
    texts = ["Gate code at office\nDo not notify the tenants\nKeys at reception"]
    assert find_line(texts, RULES.no_notice_phrases, 200) == "Do not notify the tenants"
