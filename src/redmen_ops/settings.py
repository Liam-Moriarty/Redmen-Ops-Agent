"""Service settings, read from the environment. No secret has a default."""

from __future__ import annotations

import os
from collections.abc import Callable, Mapping, MutableMapping
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Literal, NamedTuple, cast
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, SecretStr, ValidationError

_API_KEY_VARIABLES = ("GOOGLE_API_KEY", "GEMINI_API_KEY")


class SettingsError(Exception):
    """The configuration is unsafe or incomplete; the service must not start."""


class Settings(BaseModel):
    model_config = ConfigDict(frozen=True)

    hub_agent_key: SecretStr
    gemini: Literal["vertex", "off"]
    model: str
    host: str
    port: int
    public_url: str
    department: str
    leads: tuple[str, ...]
    data_source: Literal["fixture", "simpro_uat"]
    ledger_path: Path
    fixture_dir: Path
    version: str
    # which deployment this is (deploy.ps1 sets it); "" when run by hand. Picks the agent's Hub key and name.
    environment: Literal["", "dev", "stage", "main", "test"] = ""
    # read and checked only when data_source is simpro_uat; empty, 1, None and 10 otherwise
    simpro_uat_url: str = ""
    simpro_uat_key: SecretStr = SecretStr("")
    simpro_uat_company: int = 1
    replay_day: date | None = None
    uat_max_visits: int = 10


UAT_HOST = "mcp.redadair.com.au"
UAT_MAX_VISITS_LIMIT = 50
ENVIRONMENTS = ("", "dev", "stage", "main", "test")


class _UatSettings(NamedTuple):
    url: str
    key: SecretStr
    company: int
    replay_day: date
    max_visits: int


def _uat_settings(get: Callable[[str, str], str]) -> _UatSettings:
    """The Simpro UAT settings, each checked; the messages name the setting, never its value."""
    url = get("SIMPRO_UAT_MCP_URL", "")
    parts = urlsplit(url)
    if parts.scheme != "https":
        raise SettingsError("SIMPRO_UAT_MCP_URL must use https")
    if parts.hostname != UAT_HOST or parts.port is not None or parts.username or parts.password:
        raise SettingsError(f"SIMPRO_UAT_MCP_URL must be on {UAT_HOST}")
    key = get("SIMPRO_UAT_MCP_KEY", "")
    if not key.strip():
        raise SettingsError("SIMPRO_UAT_MCP_KEY is required for the Simpro UAT source")
    try:
        replay_day = date.fromisoformat(get("REDMEN_OPS_REPLAY_DAY", ""))
    except ValueError:
        raise SettingsError("REDMEN_OPS_REPLAY_DAY must be a date such as 2024-11-20") from None
    try:
        company = int(get("REDMEN_OPS_UAT_COMPANY", "1"))
    except ValueError:
        raise SettingsError("REDMEN_OPS_UAT_COMPANY must be a number") from None
    try:
        max_visits = int(get("REDMEN_OPS_UAT_MAX_VISITS", "10"))
    except ValueError:
        max_visits = 0
    if not 1 <= max_visits <= UAT_MAX_VISITS_LIMIT:
        raise SettingsError(f"REDMEN_OPS_UAT_MAX_VISITS must be from 1 to {UAT_MAX_VISITS_LIMIT}")
    return _UatSettings(url, SecretStr(key), company, replay_day, max_visits)


def load_settings(env: Mapping[str, str]) -> Settings:
    """Build Settings from an environment mapping. A missing hub key is allowed here."""

    def get(name: str, default: str) -> str:
        return env.get(name) or default

    data_source = get("REDMEN_OPS_DATA_SOURCE", "fixture")
    if data_source not in ("fixture", "simpro_uat"):
        raise SettingsError("REDMEN_OPS_DATA_SOURCE must be 'fixture' or 'simpro_uat'")
    uat = _uat_settings(get) if data_source == "simpro_uat" else None
    environment = env.get("REDMEN_OPS_ENVIRONMENT", "")
    if environment not in ENVIRONMENTS:
        raise SettingsError("REDMEN_OPS_ENVIRONMENT must be dev, stage, main, test or empty")
    port = get("REDMEN_OPS_PORT", "8030")
    leads = get("REDMEN_OPS_LEADS", "admin,test_users")
    try:
        return Settings(
            hub_agent_key=SecretStr(env.get("HUB_AGENT_KEY", "")),
            gemini=cast(Literal["vertex", "off"], get("REDMEN_OPS_GEMINI", "vertex")),
            model=get("REDMEN_OPS_MODEL", "gemini-3.5-flash"),
            host=get("REDMEN_OPS_HOST", "localhost"),
            port=int(port),
            public_url=get("REDMEN_OPS_PUBLIC_URL", f"http://localhost:{port}/a2a"),
            department=get("REDMEN_OPS_DEPARTMENT", "IT Systems"),
            leads=tuple(x.strip() for x in leads.split(",") if x.strip()),
            data_source=cast(Literal["fixture", "simpro_uat"], data_source),
            ledger_path=Path(get("REDMEN_OPS_LEDGER_PATH", "/data/ledger.sqlite3")),
            fixture_dir=Path(get("REDMEN_OPS_FIXTURE_DIR", str(Path(__file__).parent / "fixtures"))),
            version=get("REDMEN_OPS_VERSION", "0.1.0"),
            environment=cast(Literal["", "dev", "stage", "main", "test"], environment),
            simpro_uat_url=uat.url if uat else "",
            simpro_uat_key=uat.key if uat else SecretStr(""),
            simpro_uat_company=uat.company if uat else 1,
            replay_day=uat.replay_day if uat else None,
            uat_max_visits=uat.max_visits if uat else 10,
        )
    except (ValidationError, ValueError) as exc:
        raise SettingsError(f"invalid settings: {type(exc).__name__}") from None


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return load_settings(os.environ)


def reset_settings() -> None:
    get_settings.cache_clear()


def configure_model_access(settings: Settings, env: MutableMapping[str, str] | None = None) -> None:
    """Allow only Vertex AI with application default credentials. Refuse API keys."""
    if settings.gemini == "off":
        return
    target = os.environ if env is None else env
    if any(target.get(name) for name in _API_KEY_VARIABLES):
        raise SettingsError("A Gemini API key is set; company policy allows Vertex AI only")
    if not target.get("GOOGLE_CLOUD_PROJECT"):
        raise SettingsError("GOOGLE_CLOUD_PROJECT is required for Vertex AI")
    credentials = target.get("GOOGLE_APPLICATION_CREDENTIALS")
    if credentials and not Path(credentials).is_file():
        raise SettingsError("GOOGLE_APPLICATION_CREDENTIALS names a file that does not exist")
    target["GOOGLE_GENAI_USE_VERTEXAI"] = "TRUE"
