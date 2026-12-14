"""The factory builds the readers of the chosen data source, and refuses saved data made by another one."""

from collections.abc import Iterator
from datetime import date, datetime
from pathlib import Path

import pytest

from redmen_ops.clock import SYDNEY
from redmen_ops.gateways import factory
from redmen_ops.gateways.fixture_forms import FixtureForms
from redmen_ops.gateways.fixture_simpro import FixtureSimpro
from redmen_ops.gateways.uat_simpro import UatForms, UatSimpro
from redmen_ops.settings import SettingsError, reset_settings

UAT = {
    "REDMEN_OPS_DATA_SOURCE": "simpro_uat",
    "SIMPRO_UAT_MCP_URL": "https://mcp.redadair.com.au/simprouat/mcp",
    "SIMPRO_UAT_MCP_KEY": "k" * 40,
    "REDMEN_OPS_REPLAY_DAY": "2024-11-20",
}
UAT_NAMES = (*UAT, "REDMEN_OPS_UAT_COMPANY", "REDMEN_OPS_UAT_MAX_VISITS")


@pytest.fixture
def data(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    folder = tmp_path / "data"
    monkeypatch.setenv("REDMEN_OPS_CLOCK_FILE", str(tmp_path / "offset.txt"))
    monkeypatch.setenv("REDMEN_OPS_LEDGER_PATH", str(folder / "ledger.sqlite3"))
    for name in UAT_NAMES:
        monkeypatch.delenv(name, raising=False)
    reset_settings()
    factory.reset_gateways()
    yield folder
    factory.reset_gateways()
    reset_settings()


def use(monkeypatch: pytest.MonkeyPatch, env: dict[str, str]) -> None:
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    reset_settings()
    factory.reset_gateways()


def test_the_uat_source_builds_the_uat_readers(data: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    use(monkeypatch, UAT)
    assert isinstance(factory.get_simpro(), UatSimpro) and isinstance(factory.get_forms(), UatForms)
    assert factory.get_clock().now() == datetime(2024, 11, 20, 7, 0, tzinfo=SYDNEY)
    assert (data / "data-source.txt").read_text(encoding="utf-8").strip() == "simpro_uat:2024-11-20"
    assert not (data / "fixture-anchor.txt").exists()


def test_the_fixture_source_is_unchanged(data: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(factory, "today_in_sydney", lambda: date(2026, 12, 28))
    assert isinstance(factory.get_simpro(), FixtureSimpro) and isinstance(factory.get_forms(), FixtureForms)
    assert (data / "data-source.txt").read_text(encoding="utf-8").strip() == "fixture"
    assert (data / "fixture-anchor.txt").read_text(encoding="utf-8").strip() == "2026-12-28"


@pytest.mark.parametrize(
    ("before", "now"),
    [
        ("fixture", UAT),
        ("simpro_uat:2024-11-20", {}),
        ("simpro_uat:2024-11-20", {**UAT, "REDMEN_OPS_REPLAY_DAY": "2024-11-13"}),
    ],
)
def test_another_source_or_day_over_old_data_stops_the_start(
    before: str, now: dict[str, str], data: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data.mkdir(parents=True)
    (data / "data-source.txt").write_text(before + "\n", encoding="utf-8")
    use(monkeypatch, now)
    with pytest.raises(SettingsError, match="docker compose down -v"):
        factory.get_simpro()
    assert (data / "data-source.txt").read_text(encoding="utf-8").strip() == before  # nothing overwritten


def test_an_old_data_folder_without_a_marker_counts_as_fixture(
    data: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data.mkdir(parents=True)
    (data / "ledger.sqlite3").write_bytes(b"")
    use(monkeypatch, UAT)
    with pytest.raises(SettingsError, match="docker compose down -v"):
        factory.get_simpro()
    factory.reset_gateways()
    reset_settings()
    for name in UAT_NAMES:
        monkeypatch.delenv(name, raising=False)
    use(monkeypatch, {})
    assert isinstance(factory.get_simpro(), FixtureSimpro)
    assert (data / "data-source.txt").read_text(encoding="utf-8").strip() == "fixture"


def test_the_same_source_starts_again(data: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    use(monkeypatch, UAT)
    factory.get_simpro()
    use(monkeypatch, UAT)
    assert isinstance(factory.get_simpro(), UatSimpro)


async def test_uat_has_no_whiteboard(data: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    use(monkeypatch, UAT)
    assert await factory.get_whiteboard().list_qualifications() is None


async def test_the_fixture_source_has_a_whiteboard(data: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(factory, "today_in_sydney", lambda: date(2026, 12, 28))
    assert await factory.get_whiteboard().list_qualifications()
