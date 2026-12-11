import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from redmen_ops.clock import Clock, OffsetClock, SystemClock, hhmm
from redmen_ops.devtools import clock as clock_cli

SYDNEY = ZoneInfo("Australia/Sydney")


def test_system_clock_is_aware_and_in_sydney() -> None:
    now = SystemClock().now()
    assert now.tzinfo is not None and now.utcoffset() in (timedelta(hours=10), timedelta(hours=11))


def test_offset_clock_adds_minutes(tmp_path: Path) -> None:
    state = tmp_path / "offset.txt"
    state.write_text("45", encoding="utf-8")
    clock: Clock = OffsetClock(state)
    delta = clock.now() - datetime.now(SYDNEY)
    assert timedelta(minutes=44, seconds=50) < delta < timedelta(minutes=45, seconds=10)


def test_a_missing_state_file_means_no_offset(tmp_path: Path) -> None:
    delta = OffsetClock(tmp_path / "none.txt").now() - datetime.now(SYDNEY)
    assert abs(delta) < timedelta(seconds=5)


def test_a_start_freezes_the_clock_and_the_offset_moves_it(tmp_path: Path) -> None:
    state = tmp_path / "offset.txt"
    start = datetime(2026, 12, 28, 7, 0, tzinfo=SYDNEY)
    clock = OffsetClock(state, start=start)
    assert clock.now() == start
    state.write_text("90", encoding="utf-8")
    assert clock.now() == datetime(2026, 12, 28, 8, 30, tzinfo=SYDNEY)
    assert clock.now().tzinfo is not None


def test_a_start_without_a_zone_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="time zone"):
        OffsetClock(tmp_path / "x.txt", start=datetime(2026, 12, 28, 7, 0))


def test_the_cli_adds_resets_and_shows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    state = tmp_path / "clock-offset.txt"
    monkeypatch.setenv("REDMEN_OPS_CLOCK_FILE", str(state))
    assert clock_cli.main(["+45"]) == 0
    assert clock_cli.main(["+15"]) == 0
    assert state.read_text(encoding="utf-8").strip() == "60"
    capsys.readouterr()
    assert clock_cli.main(["show"]) == 0
    assert "60" in capsys.readouterr().out
    assert clock_cli.main(["reset"]) == 0
    assert state.read_text(encoding="utf-8").strip() == "0"


def test_show_prints_the_made_up_time_from_the_kept_day(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("REDMEN_OPS_CLOCK_FILE", str(tmp_path / "clock-offset.txt"))
    monkeypatch.setenv("REDMEN_OPS_LEDGER_PATH", str(tmp_path / "ledger.sqlite3"))
    (tmp_path / "fixture-anchor.txt").write_text("2026-12-28\n", encoding="utf-8")
    assert clock_cli.main(["+110"]) == 0
    capsys.readouterr()
    assert clock_cli.main(["show"]) == 0
    assert capsys.readouterr().out.strip() == (
        "clock offset: 110 minutes; made-up time now: 2026-12-28T08:50+11:00"
    )
    assert clock_cli.main(["reset"]) == 0
    capsys.readouterr()
    clock_cli.main(["show"])
    assert capsys.readouterr().out.strip().endswith("made-up time now: 2026-12-28T07:00+11:00")


def test_show_before_the_first_start_uses_today_and_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("REDMEN_OPS_CLOCK_FILE", str(tmp_path / "clock-offset.txt"))
    monkeypatch.setenv("REDMEN_OPS_LEDGER_PATH", str(tmp_path / "ledger.sqlite3"))
    assert clock_cli.main(["show"]) == 0
    today = datetime.now(SYDNEY).date().isoformat()
    assert f"made-up time now: {today}T07:00" in capsys.readouterr().out
    assert not (tmp_path / "fixture-anchor.txt").exists()


def test_one_hhmm_formatter_gives_sydney_time() -> None:
    from datetime import UTC

    assert hhmm(datetime(2026, 12, 27, 21, 41, tzinfo=UTC)) == "08:41"  # 08:41 next day in Sydney (UTC+11)
    assert hhmm(datetime(2026, 12, 28, 9, 4, tzinfo=SYDNEY)) == "09:04"


def test_the_cli_refuses_nonsense(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("REDMEN_OPS_CLOCK_FILE", str(tmp_path / "c.txt"))
    assert clock_cli.main(["soon"]) == 2
    assert clock_cli.main([]) == 2


def test_the_cli_runs_as_a_module(tmp_path: Path) -> None:
    state = tmp_path / "c.txt"
    result = subprocess.run(
        [sys.executable, "-m", "redmen_ops.devtools.clock", "+10"],
        env={"REDMEN_OPS_CLOCK_FILE": str(state), "PYTHONPATH": str(Path(clock_cli.__file__).parents[2])},
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert state.read_text(encoding="utf-8").strip() == "10"


def test_show_in_a_replay_prints_the_replay_day(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # found on dev (11 Dec 2026): the tool printed today's date while the crews used the replay day
    monkeypatch.setenv("REDMEN_OPS_CLOCK_FILE", str(tmp_path / "clock-offset.txt"))
    monkeypatch.setenv("REDMEN_OPS_LEDGER_PATH", str(tmp_path / "ledger.sqlite3"))
    monkeypatch.setenv("REDMEN_OPS_DATA_SOURCE", "simpro_uat")
    monkeypatch.setenv("SIMPRO_UAT_MCP_URL", "https://mcp.redadair.com.au/simprouat/mcp")
    monkeypatch.setenv("SIMPRO_UAT_MCP_KEY", "a-key-for-the-test")
    monkeypatch.setenv("REDMEN_OPS_REPLAY_DAY", "2024-11-20")
    assert clock_cli.main(["+180"]) == 0
    capsys.readouterr()
    assert clock_cli.main(["show"]) == 0
    assert capsys.readouterr().out.strip().endswith("made-up time now: 2024-11-20T10:00+11:00")
