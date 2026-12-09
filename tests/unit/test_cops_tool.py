"""The stand-in for COPS: a job added while the service runs shows up without a restart."""

import json
from collections.abc import Iterator
from pathlib import Path

import pytest
from helpers import BASE_DAY, FIXTURES, FixedClock, deps_at, run_crew

from redmen_ops.crews import job_board, scheduling
from redmen_ops.deps import set_deps
from redmen_ops.devtools import cops
from redmen_ops.gateways.factory import reset_gateways
from redmen_ops.gateways.fixture_simpro import HANDED_OVER_FILE, FixtureSimpro
from redmen_ops.settings import reset_settings
from redmen_ops.store.ledger import Ledger
from redmen_ops.watch.jobs import JobState, job_lines


@pytest.fixture
def data(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    monkeypatch.setenv("REDMEN_OPS_LEDGER_PATH", str(tmp_path / "ledger.sqlite3"))
    monkeypatch.setenv("REDMEN_OPS_CLOCK_FILE", str(tmp_path / "clock-offset.txt"))
    for reset in (reset_settings, reset_gateways, lambda: set_deps(None)):
        reset()
    yield tmp_path
    for reset in (reset_settings, reset_gateways, lambda: set_deps(None)):
        reset()


def test_the_tool_adds_a_job_in_simpros_shape_and_numbers_it_after_the_last(
    data: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cops.main(["Annual hydrant flow test", "--site", "3395"]) == 0
    assert cops.main(["Replacement of fire blanket"]) == 0
    out = capsys.readouterr().out
    assert "Job 20431 added: Annual hydrant flow test at Bayview Medical Centre" in out
    assert "Job 20431 added" in out
    first, second = json.loads((data / HANDED_OVER_FILE).read_text(encoding="utf-8"))
    assert first["ID"] == 20431 and first["Technicians"] == [] and first["Site"]["ID"] == 3395
    assert first["DateIssued"] and second["Site"]["ID"] == 3391
    assert cops.main(["--clear"]) == 0 and not (data / HANDED_OVER_FILE).exists()


def test_an_unknown_site_is_refused(data: Path) -> None:
    with pytest.raises(SystemExit, match="No site 1"):
        cops.main(["A job", "--site", "1"])


async def test_an_added_job_is_read_without_a_restart_and_gets_its_own_card(tmp_path: Path) -> None:
    extra = tmp_path / HANDED_OVER_FILE
    clock = FixedClock(BASE_DAY, "11:00")
    simpro = FixtureSimpro(FIXTURES, clock=clock, anchor=BASE_DAY, handed_over=extra)
    ledger = Ledger(tmp_path / "ledger.sqlite3")
    from dataclasses import replace

    deps = replace(deps_at("11:00", ledger), simpro=simpro, clock=clock)
    assert len(await job_lines(deps)) == 14
    set_deps(deps)
    try:
        await scheduling.find()  # the first read gives nothing
        before = [i["job"] for i in await scheduling.find()]
        assert "schedule:20431" not in before
        record = cops.new_job("Annual hydrant flow test", 3395, BASE_DAY, [])
        extra.write_text(json.dumps([record]), encoding="utf-8")
        after = [i["job"] for i in await scheduling.find()]
        assert after == [*before, "schedule:20431"]
        await job_board.find()
        assert not any(i["job"].startswith("new_job:") for i in await job_board.find())
    finally:
        set_deps(None)
    lines = await job_lines(deps)
    assert lines[-1].job_id == 20431 and lines[-1].state is JobState.NOT_SCHEDULED
    result, (card,) = await run_crew(scheduling.run, "schedule:20431", deps, "scheduling")
    assert result.outcome == "done" and card["id"] == "schedule-20431" and card["job"] == "20431"
    assert card["title"] == "Proposed technician: Bayview Medical Centre - 2 Bayview Terrace"


async def test_an_added_job_never_replaces_a_made_up_one(tmp_path: Path) -> None:
    extra = tmp_path / HANDED_OVER_FILE
    record = {**cops.new_job("Something else", 3391, BASE_DAY, []), "ID": 20417}
    extra.write_text(json.dumps([record]), encoding="utf-8")
    simpro = FixtureSimpro(FIXTURES, clock=FixedClock(BASE_DAY, "11:00"), anchor=BASE_DAY, handed_over=extra)
    job = await simpro.get_job(20417)
    assert job is not None and job.name == "Monthly fire detection and sprinkler test"


async def test_a_broken_file_is_ignored(tmp_path: Path) -> None:
    extra = tmp_path / HANDED_OVER_FILE
    extra.write_text("{not json", encoding="utf-8")
    simpro = FixtureSimpro(FIXTURES, clock=FixedClock(BASE_DAY, "11:00"), anchor=BASE_DAY, handed_over=extra)
    assert len(await simpro.list_jobs()) == 14
