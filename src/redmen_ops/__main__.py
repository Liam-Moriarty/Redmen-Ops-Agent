"""Serve Redmen Ops: `python -m redmen_ops`."""

from __future__ import annotations

import sys

import uvicorn

from redmen_ops.app import build
from redmen_ops.logging_config import configure_logging, get_logger
from redmen_ops.settings import SettingsError, configure_model_access, get_settings

NO_KEY = "HUB_AGENT_KEY is not set. Use the key the Hub showed when this agent was connected."


def main() -> None:
    configure_logging()
    try:
        settings = get_settings()
    except SettingsError as error:
        print(str(error), file=sys.stderr)
        raise SystemExit(2) from None
    if not settings.hub_agent_key.get_secret_value():
        print(NO_KEY, file=sys.stderr)
        raise SystemExit(2)
    try:
        configure_model_access(settings)
    except SettingsError as error:
        print(str(error), file=sys.stderr)
        raise SystemExit(2) from None
    get_logger("redmen_ops").info(
        "Redmen Ops is starting on port %s with the %s data source and model %s",
        settings.port,
        settings.data_source,
        settings.model if settings.gemini != "off" else "none (model access off)",
    )
    uvicorn.run(
        build().local_app(settings.public_url),
        host=settings.host,
        port=settings.port,
        log_config=None,
        access_log=False,
    )


if __name__ == "__main__":
    main()
