import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from redmen_ops.clock import Clock, OffsetClock, SystemClock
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
