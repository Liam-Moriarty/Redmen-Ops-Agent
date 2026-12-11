import re
import subprocess
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
COMPOSE = ROOT / "deploy" / "compose.yml"
ENVS = ("dev", "stage", "main")


def load_compose() -> dict:
    return yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))


def read_env(path: Path) -> dict[str, str]:
    values = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.lstrip().startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip()
    return values


def test_compose_hardening():
    service = load_compose()["services"]["redmen-ops"]
    assert service["read_only"] is True
    assert "/tmp" in service["tmpfs"]  # noqa: S108
    assert service["cap_drop"] == ["ALL"]
    assert "no-new-privileges:true" in service["security_opt"]
    assert service["healthcheck"]["test"][0] == "CMD"
    assert service["ports"] == ["127.0.0.1:${REDMEN_OPS_HOST_PORT}:8030"]
    assert "./.gcloud:/gcloud:ro" in service["volumes"]
    assert "ledger:/data" in service["volumes"]
    env = service["environment"]
    assert env["REDMEN_OPS_HOST"] == "0.0.0.0"  # noqa: S104
    assert env["REDMEN_OPS_PORT"] == "8030"
    assert env["REDMEN_OPS_LEDGER_PATH"] == "/data/ledger.sqlite3"
    assert env["GOOGLE_APPLICATION_CREDENTIALS"] == "/gcloud/application_default_credentials.json"
    assert env["REDMEN_OPS_PUBLIC_URL"] == "http://host.docker.internal:${REDMEN_OPS_HOST_PORT}/a2a"
    assert "ledger" in load_compose()["volumes"]


def test_compose_has_no_build():
    service = load_compose()["services"]["redmen-ops"]
    assert "build" not in service
    assert service["image"] == "${REDMEN_OPS_IMAGE}:${REDMEN_OPS_TAG}"
    assert "REDMEN_OPS_ENV_FILE" in COMPOSE.read_text(encoding="utf-8")
    assert "ghcr.io" not in COMPOSE.read_text(encoding="utf-8")


DATA_SOURCES = {"dev": "simpro_uat", "stage": "simpro_uat", "main": "fixture"}  # Fernando, 11 Dec 2026


def test_env_examples_exist_and_data_source():
    for name in ENVS:
        path = ROOT / f".env.{name}.example"
        assert path.exists(), path
        values = read_env(path)
        assert values["REDMEN_OPS_DATA_SOURCE"] == DATA_SOURCES[name], name
        assert values["HUB_AGENT_KEY"] == ""
        assert values["SIMPRO_UAT_MCP_KEY"] == ""  # the personal key is never committed
        assert values["SIMPRO_UAT_MCP_URL"] == "https://mcp.redadair.com.au/simprouat/mcp"
    example = read_env(ROOT / ".env.example")
    for name in ENVS:
        assert set(example) <= set(read_env(ROOT / f".env.{name}.example"))


def test_env_examples_hold_no_secret_values():
    key_like = re.compile(r"AIza[0-9A-Za-z_-]{20,}|sk-[0-9A-Za-z]{20,}|ghp_[0-9A-Za-z]{20,}|[0-9a-f]{32,}")
    for name in ENVS:
        values = read_env(ROOT / f".env.{name}.example")
        for key, value in values.items():
            if "KEY" in key or "TOKEN" in key or "SECRET" in key:
                assert value == "", key
            assert not key_like.search(value), key


def check_ignore(path: str) -> bool:
    result = subprocess.run(["git", "check-ignore", "-q", path], cwd=ROOT)  # noqa: S603, S607
    return result.returncode == 0


def test_gitignore_keeps_real_env_out():
    for name in ENVS:
        assert check_ignore(f".env.{name}")
        assert not check_ignore(f".env.{name}.example")


def test_deploy_script_is_powershell_5_safe():
    text = (ROOT / "scripts" / "deploy.ps1").read_text(encoding="utf-8")
    assert "&&" not in text and "||" not in text
    assert "ghcr.io/liam-moriarty" not in text
    assert "image.env" in text


def test_each_environment_tells_the_container_its_name():
    # the agent's Hub key depends on it: dev and stage must not reuse production's agent
    env = load_compose()["services"]["redmen-ops"]["environment"]
    assert env["REDMEN_OPS_ENVIRONMENT"] == "${REDMEN_OPS_ENVIRONMENT}"
    deploy = (ROOT / "scripts" / "deploy.ps1").read_text(encoding="utf-8")
    assert "$env:REDMEN_OPS_ENVIRONMENT = $Name" in deploy
