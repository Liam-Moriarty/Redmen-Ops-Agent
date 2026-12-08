from pathlib import Path

import pytest

from redmen_ops.settings import (
    SettingsError,
    configure_model_access,
    get_settings,
    load_settings,
    reset_settings,
)

load = load_settings


def test_defaults():
    s = load({"HUB_AGENT_KEY": "k"})
    assert (s.port, s.model, s.data_source) == (8030, "gemini-3.5-flash", "fixture")
    assert not hasattr(s, "timezone") and not hasattr(s, "company_id")  # nothing read them
    assert s.public_url == "http://localhost:8030/a2a"
    assert s.leads == ("admin", "test_users")
    assert s.department == "IT Systems"
    assert s.ledger_path == Path("/data/ledger.sqlite3")
    assert s.fixture_dir.name == "fixtures"
    assert (s.gemini, s.version, s.host) == ("vertex", "0.1.0", "localhost")


def test_empty_environment_does_not_raise():
    assert load({}).hub_agent_key.get_secret_value() == ""


def test_overrides():
    s = load({"REDMEN_OPS_PORT": "9000", "REDMEN_OPS_LEADS": "a, b", "REDMEN_OPS_PUBLIC_URL": "http://x/a2a"})
    assert s.port == 9000
    assert s.leads == ("a", "b")
    assert s.public_url == "http://x/a2a"


def test_bad_port_is_refused():
    with pytest.raises(SettingsError):
        load({"REDMEN_OPS_PORT": "abc"})


def test_key_is_never_shown():
    s = load({"HUB_AGENT_KEY": "super-secret-value"})
    assert "super-secret-value" not in repr(s)
    assert "super-secret-value" not in s.model_dump_json()


def test_an_api_key_stops_the_service():
    with pytest.raises(SettingsError, match="API key"):
        configure_model_access(
            load({"HUB_AGENT_KEY": "k", "GOOGLE_API_KEY": "x", "REDMEN_OPS_GEMINI": "vertex"}),
            env={"GOOGLE_API_KEY": "x", "GOOGLE_CLOUD_PROJECT": "p"},
        )


def test_vertex_needs_a_project():
    with pytest.raises(SettingsError, match="GOOGLE_CLOUD_PROJECT"):
        configure_model_access(load({"REDMEN_OPS_GEMINI": "vertex"}), env={})


def test_missing_credentials_file_is_refused(tmp_path):
    env = {"GOOGLE_CLOUD_PROJECT": "p", "GOOGLE_APPLICATION_CREDENTIALS": str(tmp_path / "none.json")}
    with pytest.raises(SettingsError, match="GOOGLE_APPLICATION_CREDENTIALS"):
        configure_model_access(load({"REDMEN_OPS_GEMINI": "vertex"}), env=env)


def test_vertex_sets_the_vertex_flag():
    env = {"GOOGLE_CLOUD_PROJECT": "p"}
    configure_model_access(load({"REDMEN_OPS_GEMINI": "vertex"}), env=env)
    assert env["GOOGLE_GENAI_USE_VERTEXAI"] == "TRUE"


def test_off_mode_does_nothing():
    env = {"GEMINI_API_KEY": "x"}
    configure_model_access(load({"REDMEN_OPS_GEMINI": "off"}), env=env)
    assert env == {"GEMINI_API_KEY": "x"}


def test_unknown_data_source_is_refused():
    with pytest.raises(SettingsError, match="DATA_SOURCE"):
        load({"REDMEN_OPS_DATA_SOURCE": "simpro"})


def test_unknown_gemini_mode_is_refused():
    with pytest.raises(SettingsError):
        load({"REDMEN_OPS_GEMINI": "ai-studio"})


def test_get_settings_is_cached(monkeypatch):
    reset_settings()
    monkeypatch.setenv("REDMEN_OPS_PORT", "8111")
    assert get_settings() is get_settings()
    assert get_settings().port == 8111
    monkeypatch.setenv("REDMEN_OPS_PORT", "8222")
    reset_settings()
    assert get_settings().port == 8222
    reset_settings()
