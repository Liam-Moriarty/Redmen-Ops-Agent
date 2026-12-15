from datetime import date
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


# the Simpro UAT source

UAT = {
    "REDMEN_OPS_DATA_SOURCE": "simpro_uat",
    "SIMPRO_UAT_MCP_URL": "https://mcp.redadair.com.au/simprouat/mcp",
    "SIMPRO_UAT_MCP_KEY": "k" * 40,
    "REDMEN_OPS_REPLAY_DAY": "2024-11-20",
}


def test_uat_source_reads_its_settings():
    s = load(UAT)
    assert (s.data_source, s.simpro_uat_company, s.replay_day, s.uat_max_visits) == (
        "simpro_uat",
        1,
        date(2024, 11, 20),
        10,
    )
    assert s.simpro_uat_url == "https://mcp.redadair.com.au/simprouat/mcp"
    assert s.simpro_uat_key.get_secret_value() == "k" * 40
    assert "k" * 40 not in repr(s) and "k" * 40 not in s.model_dump_json()


def test_uat_company_and_visit_cap_can_be_set():
    s = load({**UAT, "REDMEN_OPS_UAT_COMPANY": "8", "REDMEN_OPS_UAT_MAX_VISITS": "50"})
    assert (s.simpro_uat_company, s.uat_max_visits) == (8, 50)


def test_fixture_stays_the_default_and_needs_no_uat_setting():
    s = load({})
    assert s.data_source == "fixture" and s.replay_day is None
    key = s.simpro_uat_key.get_secret_value()
    assert (s.simpro_uat_url, key, s.simpro_uat_company, s.uat_max_visits) == ("", "", 1, 10)


def test_fixture_ignores_uat_settings_left_in_the_environment():
    s = load({"SIMPRO_UAT_MCP_KEY": "k" * 40, "REDMEN_OPS_REPLAY_DAY": "nonsense"})
    assert s.data_source == "fixture" and s.replay_day is None
    assert s.simpro_uat_key.get_secret_value() == ""


@pytest.mark.parametrize(
    ("change", "words"),
    [
        ({"SIMPRO_UAT_MCP_KEY": ""}, "SIMPRO_UAT_MCP_KEY"),
        ({"REDMEN_OPS_REPLAY_DAY": ""}, "REDMEN_OPS_REPLAY_DAY"),
        ({"REDMEN_OPS_REPLAY_DAY": "20 Nov"}, "REDMEN_OPS_REPLAY_DAY"),
        ({"SIMPRO_UAT_MCP_URL": "http://mcp.redadair.com.au/simprouat/mcp"}, "https"),
        ({"SIMPRO_UAT_MCP_URL": "https://example.com/simprouat/mcp"}, "mcp.redadair.com.au"),
        ({"SIMPRO_UAT_MCP_URL": "https://mcp.redadair.com.au.evil.example/x"}, "mcp.redadair.com.au"),
        ({"REDMEN_OPS_UAT_MAX_VISITS": "0"}, "REDMEN_OPS_UAT_MAX_VISITS"),
        ({"REDMEN_OPS_UAT_MAX_VISITS": "51"}, "REDMEN_OPS_UAT_MAX_VISITS"),
        ({"REDMEN_OPS_UAT_MAX_VISITS": "ten"}, "REDMEN_OPS_UAT_MAX_VISITS"),
        ({"REDMEN_OPS_UAT_COMPANY": "x"}, "REDMEN_OPS_UAT_COMPANY"),
        ({"REDMEN_OPS_DATA_SOURCE": "simpro"}, "REDMEN_OPS_DATA_SOURCE"),
    ],
)
def test_unsafe_uat_settings_stop_the_start(change, words):
    with pytest.raises(SettingsError) as err:
        load({**UAT, **change})
    assert words in str(err.value) and "k" * 40 not in str(err.value)


def test_environment_defaults_to_none_given():
    assert load({}).environment == ""


@pytest.mark.parametrize("name", ["dev", "stage", "main", "test"])
def test_environment_names_are_accepted(name: str):
    assert load({"REDMEN_OPS_ENVIRONMENT": name}).environment == name


def test_an_unknown_environment_is_refused():
    with pytest.raises(SettingsError, match="REDMEN_OPS_ENVIRONMENT"):
        load({"REDMEN_OPS_ENVIRONMENT": "prod"})
