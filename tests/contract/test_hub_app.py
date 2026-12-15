import json
import os
import re
import subprocess
import sys
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest
from google.adk.agents import LlmAgent
from redadair_hub_agent import HubAgent
from redadair_hub_agent import check as kit_check

from redmen_ops.app import LOOKS, build
from redmen_ops.settings import reset_settings

pytestmark = pytest.mark.filterwarnings("ignore:Using `httpx` with `starlette.testclient`")

FAKE_API_VALUE = "-".join(["an", "api", "value", "for", "the", "test"])
SENTENCE = "HUB_AGENT_KEY is not set. Use the key the Hub showed when this agent was connected."


def stub_agent() -> LlmAgent:
    return LlmAgent(name="stub", model="gemini-3.5-flash", instruction="Say hello.")


def run_service(tmp_path: Path, **env: str) -> subprocess.CompletedProcess[str]:
    base = {
        k: v for k, v in os.environ.items() if k not in ("GOOGLE_API_KEY", "GEMINI_API_KEY", "HUB_AGENT_KEY")
    }
    base.update(
        REDMEN_OPS_LEDGER_PATH=str(tmp_path / "ledger.sqlite3"),
        REDMEN_OPS_CLOCK_FILE=str(tmp_path / "clock.txt"),
        **env,
    )
    return subprocess.run(
        [sys.executable, "-m", "redmen_ops"],
        env=base,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


def test_the_hub_agent_declares_what_it_is() -> None:
    app = build(captain_agent=stub_agent())
    assert isinstance(app, HubAgent)
    assert app.captain.key == "redmen-ops-main" and app.captain.name == "Redmen Ops"
    assert [c.key for c in app.crews] == [
        "visit-watch",
        "client-notice",
        "field-notes",
        "service-report",
        "job-board",
        "scheduling",
    ]
    assert [(lk.crew, lk.every_minutes) for lk in app.looks] == [
        ("visit-watch", 10),
        ("client-notice", 10),
        ("field-notes", 10),
        ("service-report", 10),
        ("job-board", 10),
        ("scheduling", 10),
    ]
    assert app.version == "0.1.0"


@pytest.mark.parametrize(
    ("environment", "key", "name"),
    [
        ("", "redmen-ops-main", "Redmen Ops"),  # redmen-ops is stuck in the Hub as removed
        ("main", "redmen-ops-main", "Redmen Ops"),
        ("dev", "redmen-ops-devs", "Redmen Ops (dev)"),  # redmen-ops-dev is stuck in the Hub as removed
        ("stage", "redmen-ops-stage", "Redmen Ops (stage)"),
        ("test", "redmen-ops-test", "Redmen Ops (test)"),  # a walk-through the Hub has not seen before
    ],
)
def test_each_environment_is_its_own_agent_in_the_hub(
    monkeypatch: pytest.MonkeyPatch, environment: str, key: str, name: str
) -> None:
    # the Hub knows an agent by its key, so dev and stage must not reuse production's (Fernando, 11 Dec 2026)
    monkeypatch.setenv("REDMEN_OPS_ENVIRONMENT", environment)
    reset_settings()
    try:
        app = build(captain_agent=stub_agent())
    finally:
        monkeypatch.delenv("REDMEN_OPS_ENVIRONMENT")
        reset_settings()
    assert (app.captain.key, app.captain.name) == (key, name)
    assert app.crews[0].key == "visit-watch"  # crew keys belong to the agent and stay the same


def test_it_declares_no_writes_and_takes_no_files() -> None:
    app = build(captain_agent=stub_agent())
    assert app.writes == [] and app.accept_files is False
    ext = app.extension()
    assert ext["writes"] == [] and ext["accept_files"] is False
    assert ext["model_settings"]["compaction"] is True


def test_it_declares_what_it_reads() -> None:
    app = build(captain_agent=stub_agent())
    assert [(d["system"], d["access"]) for d in app.data] == [("Simpro", "read"), ("Redadair Forms", "read")]


def test_only_two_crews_take_decisions() -> None:
    ext = build(captain_agent=stub_agent()).extension()
    assert {c["key"]: c["decisions"] for c in ext["crews"]} == {
        "visit-watch": False,
        "client-notice": True,
        "field-notes": False,
        "service-report": True,
        "job-board": False,
        "scheduling": False,
    }


def test_every_look_has_a_finder() -> None:
    app = build(captain_agent=stub_agent())
    assert len(LOOKS) == 6
    for lk in app.looks:
        assert callable(lk.find), lk.crew
    assert all(entry["finds"] for entry in app.extension()["looks"])


def test_the_extension_holds_no_secret_and_no_contact_details() -> None:
    value = "-".join(["must", "never", "show", "up", "anywhere"])
    os.environ["HUB_AGENT_KEY"] = value
    try:
        text = json.dumps(build(captain_agent=stub_agent()).extension())
    finally:
        del os.environ["HUB_AGENT_KEY"]
    assert value not in text
    assert not re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", text)
    assert not re.search(r"\+?\d[\d ()-]{7,}\d", text)


def test_the_kit_accepts_the_declared_extension() -> None:
    assert kit_check.contract_problems(build(captain_agent=stub_agent()).extension()) == []


def test_an_unsigned_message_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HUB_AGENT_KEY", "a-local-key-for-this-test")
    app = build(captain_agent=stub_agent())
    assert kit_check._refused(app, None)
    assert kit_check._refused(app, "another-key-" + uuid.uuid4().hex)


def test_the_card_route_answers_with_the_agent_card(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HUB_AGENT_KEY", "a-local-key-for-this-test")
    from starlette.testclient import TestClient

    app = build(captain_agent=stub_agent())
    with TestClient(app.local_app("http://localhost:8030/a2a")) as client:
        response = client.get("/a2a/card")
    assert response.status_code == 200
    assert "Redmen Ops" in response.text and "service-report" in response.text


def test_the_service_will_not_start_without_the_hub_key(tmp_path: Path) -> None:
    result = run_service(tmp_path, HUB_AGENT_KEY="", REDMEN_OPS_GEMINI="off")
    assert result.returncode == 2
    assert SENTENCE in result.stderr
    assert "Traceback" not in result.stderr


@pytest.fixture
def with_key(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[None]:
    import logging

    from redmen_ops.gateways.factory import reset_gateways
    from redmen_ops.settings import reset_settings

    monkeypatch.setenv("HUB_AGENT_KEY", "a-local-key-for-this-test")
    monkeypatch.setenv("REDMEN_OPS_GEMINI", "off")
    monkeypatch.setenv("REDMEN_OPS_PORT", "8030")
    monkeypatch.setenv(
        "REDMEN_OPS_LEDGER_PATH", str(tmp_path / "ledger.sqlite3")
    )  # main() builds the readers
    monkeypatch.setenv("REDMEN_OPS_CLOCK_FILE", str(tmp_path / "clock.txt"))
    reset_settings()
    reset_gateways()
    root = logging.getLogger()
    before = list(root.handlers)
    yield
    for handler in list(root.handlers):  # main() adds its handler on the captured stderr: take it away again
        if handler not in before:
            root.removeHandler(handler)
    reset_gateways()
    reset_settings()


UAT_ENV = {
    "HUB_AGENT_KEY": "a-local-key-for-this-test",
    "REDMEN_OPS_GEMINI": "off",
    "REDMEN_OPS_DATA_SOURCE": "simpro_uat",
    "SIMPRO_UAT_MCP_URL": "https://mcp.redadair.com.au/simprouat/mcp",
    "SIMPRO_UAT_MCP_KEY": "u" * 40,
    "REDMEN_OPS_REPLAY_DAY": "2024-11-20",
}


def test_a_uat_start_over_made_up_data_ends_with_a_plain_sentence(tmp_path: Path) -> None:
    (tmp_path / "data-source.txt").write_text("fixture\n", encoding="utf-8")
    result = run_service(tmp_path, **UAT_ENV)
    assert result.returncode == 2
    assert "Remove the data volume: docker compose down -v." in result.stderr
    assert "Traceback" not in result.stderr and "u" * 40 not in result.stderr + result.stdout


def test_a_uat_start_without_its_key_ends_with_a_plain_sentence(tmp_path: Path) -> None:
    result = run_service(tmp_path, **{**UAT_ENV, "SIMPRO_UAT_MCP_KEY": ""})
    assert result.returncode == 2
    assert "SIMPRO_UAT_MCP_KEY" in result.stderr and "Traceback" not in result.stderr


@pytest.mark.usefixtures("with_key")
def test_a_failing_set_up_ends_with_a_plain_sentence(capsys: pytest.CaptureFixture[str]) -> None:
    from redmen_ops.__main__ import main

    def broken() -> HubAgent:
        raise ValueError("rules file is missing for jane@example.com")

    served: list[object] = []
    with pytest.raises(SystemExit) as stop:
        main(build_fn=broken, serve_fn=lambda *a, **k: served.append(a))
    out = capsys.readouterr()
    assert stop.value.code == 2 and served == []
    assert "Redmen Ops could not start: its set-up is not valid. See the log for the reason." in out.err
    assert "Traceback" not in out.err + out.out
    assert "jane@example.com" not in out.err + out.out


@pytest.mark.usefixtures("with_key")
def test_a_port_in_use_ends_with_a_plain_sentence(capsys: pytest.CaptureFixture[str]) -> None:
    from redmen_ops.__main__ import main

    def busy(*args: object, **kwargs: object) -> None:
        raise OSError(98, "Address already in use")

    with pytest.raises(SystemExit) as stop:
        main(build_fn=lambda: build(captain_agent=stub_agent()), serve_fn=busy)
    out = capsys.readouterr()
    assert stop.value.code == 2
    assert "Redmen Ops could not start: port 8030 is not available." in out.err
    assert "Traceback" not in out.err + out.out


@pytest.mark.usefixtures("with_key")
def test_a_normal_shutdown_is_not_caught() -> None:
    from redmen_ops.__main__ import main

    def stopped(*args: object, **kwargs: object) -> None:
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        main(build_fn=lambda: build(captain_agent=stub_agent()), serve_fn=stopped)


def test_the_service_refuses_a_gemini_api_key_with_a_plain_message(tmp_path: Path) -> None:
    result = run_service(
        tmp_path, HUB_AGENT_KEY="some-key", REDMEN_OPS_GEMINI="vertex", GOOGLE_API_KEY=FAKE_API_VALUE
    )
    assert result.returncode == 2
    assert "company policy allows Vertex AI only" in result.stderr
    assert "Traceback" not in result.stderr
    assert FAKE_API_VALUE not in result.stderr + result.stdout
