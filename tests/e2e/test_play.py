"""The play tool (`python -m redmen_ops.devtools.play`): the Hub's looks played once, cards printed as text.

It runs on the made-up records with a clock file and a ledger in a temporary folder, and with the model off.
"""

import logging
from collections.abc import Iterator
from pathlib import Path

import pytest

from redmen_ops.deps import set_deps
from redmen_ops.devtools import play
from redmen_ops.gateways.factory import reset_gateways
from redmen_ops.guardrails.redact import contains_email, contains_phone
from redmen_ops.settings import reset_settings


@pytest.fixture
def day(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """A fresh made-up day in `tmp_path`, with the clock at 08:50 (110 minutes after 07:00)."""
    monkeypatch.setenv("REDMEN_OPS_LEDGER_PATH", str(tmp_path / "ledger.sqlite3"))
    monkeypatch.setenv("REDMEN_OPS_CLOCK_FILE", str(tmp_path / "clock-offset.txt"))
    (tmp_path / "clock-offset.txt").write_text("110\n", encoding="utf-8")
    for reset in (reset_settings, reset_gateways, lambda: set_deps(None)):
        reset()
    yield tmp_path
    root = logging.getLogger()  # the tool logs to the (captured) stderr; do not leave that handler behind
    for handler in [h for h in root.handlers if getattr(h, "_redmen_ops", False)]:
        root.removeHandler(handler)
    for reset in (reset_settings, reset_gateways, lambda: set_deps(None)):
        reset()


def run_play(capsys: pytest.CaptureFixture[str], *args: str) -> str:
    capsys.readouterr()
    assert play.main(list(args)) == 0
    return capsys.readouterr().out


def test_it_prints_the_notice_with_its_draft_and_the_not_approved_card(
    day: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = run_play(capsys)
    first, *_, last = out.strip().splitlines()
    assert first.endswith("08:50") and len(first.split()[0]) == 10  # "<anchor day> 08:50"
    assert "Visit notice to approve" in out and "48217" in out
    assert "    Hello " in out  # the draft text, indented
    assert "visit-notice-48217.txt" in out
    # nothing is approved on the made-up day, so 48213 gets the "not approved" card, not an "on the way" draft
    assert "on-the-way-48213.txt" not in out and "has not approved this visit" in out
    assert "Draft is good" in out and "Needs changes" in out and "Not needed" in out
    for crew in play.CREWS:
        assert crew in last


def test_a_second_run_plays_nothing_new_and_reset_plays_again(
    day: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    first = run_play(capsys)
    assert "Visit notice to approve" in first
    assert (day / "played.json").is_file()
    again = run_play(capsys)
    assert "Visit notice to approve" not in again and "Nothing new" in again
    # --reset forgets what was played, then plays as usual. The ledger is kept, so the notice is not drafted
    # twice: the crew says so itself and posts no new draft card.
    after_reset = run_play(capsys, "--reset")
    assert "Nothing new" not in after_reset and "[visit-48213]" in after_reset
    assert "Visit notice to approve" not in after_reset


def test_reset_forgets_what_was_played_and_keeps_the_ledger(
    day: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    run_play(capsys)
    played = (day / "played.json").read_text(encoding="utf-8")
    assert "visit-watch" in played
    run_play(capsys, "--reset", "--crew", "visit-watch")
    assert "client-notice" not in (day / "played.json").read_text(encoding="utf-8")
    assert (day / "ledger.sqlite3").is_file()


def test_one_crew_only(day: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = run_play(capsys, "--crew", "visit-watch")
    assert "Visit notice to approve" not in out
    assert out.count("\n== ") > 0
    last = out.strip().splitlines()[-1]
    assert "visit-watch" in last and "client-notice" not in last
    assert "Visit notice to approve" in run_play(capsys, "--crew", "client-notice")


def test_an_unknown_crew_is_refused(day: Path, capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        play.main(["--crew", "rostering"])


def test_no_email_address_or_phone_number_is_printed(day: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = run_play(capsys)
    assert not contains_email(out) and not contains_phone(out)


def test_a_report_with_the_model_off_prints_the_could_not_finish_card(
    day: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (day / "clock-offset.txt").write_text("515\n", encoding="utf-8")  # 15:35: 48214 is completed
    out = run_play(capsys)
    assert "Could not finish" in out
    assert "Test sheet email to approve" in out and "File: test-sheet-48213.jpg" in out  # needs no model
    assert "Service report to approve" not in out
