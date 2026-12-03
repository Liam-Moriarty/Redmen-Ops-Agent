import json
import os
import re
import subprocess
import sys
import uuid
from pathlib import Path

import pytest
from google.adk.agents import LlmAgent
from redadair_hub_agent import HubAgent
from redadair_hub_agent import check as kit_check

from redmen_ops.app import LOOKS, build

pytestmark = pytest.mark.filterwarnings("ignore:Using `httpx` with `starlette.testclient`")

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
    assert app.captain.key == "redmen-ops" and app.captain.name == "Redmen Ops"
    assert [c.key for c in app.crews] == ["visit-watch", "client-notice", "field-notes", "service-report"]
    assert [(lk.crew, lk.every_minutes) for lk in app.looks] == [
        ("visit-watch", 10),
        ("client-notice", 10),
        ("field-notes", 10),
        ("service-report", 10),
    ]
    assert app.version == "0.1.0"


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
    }


def test_every_look_has_a_finder() -> None:
    app = build(captain_agent=stub_agent())
    assert len(LOOKS) == 4
    for lk in app.looks:
        assert callable(lk.find), lk.crew
    assert all(entry["finds"] for entry in app.extension()["looks"])


def test_the_extension_holds_no_secret_and_no_contact_details() -> None:
    os.environ["HUB_AGENT_KEY"] = "a-key-that-must-never-show-up"
    try:
        text = json.dumps(build(captain_agent=stub_agent()).extension())
    finally:
        del os.environ["HUB_AGENT_KEY"]
    assert "a-key-that-must-never-show-up" not in text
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


def test_the_service_refuses_a_gemini_api_key_with_a_plain_message(tmp_path: Path) -> None:
    result = run_service(
        tmp_path, HUB_AGENT_KEY="some-key", REDMEN_OPS_GEMINI="vertex", GOOGLE_API_KEY="an-api-key-value"
    )
    assert result.returncode == 2
    assert "company policy allows Vertex AI only" in result.stderr
    assert "Traceback" not in result.stderr
    assert "an-api-key-value" not in result.stderr + result.stdout
