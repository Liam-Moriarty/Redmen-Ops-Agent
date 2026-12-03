"""Serve Redmen Ops: `python -m redmen_ops`."""

from __future__ import annotations

import sys
from collections.abc import Callable
from typing import Any

import uvicorn

from redmen_ops.app import build
from redmen_ops.guardrails.redact import redact
from redmen_ops.logging_config import configure_logging, get_logger
from redmen_ops.settings import SettingsError, configure_model_access, get_settings

NO_KEY = "HUB_AGENT_KEY is not set. Use the key the Hub showed when this agent was connected."
BAD_SET_UP = "Redmen Ops could not start: its set-up is not valid. See the log for the reason."


def _stop(sentence: str) -> SystemExit:
    print(sentence, file=sys.stderr)
    return SystemExit(2)


def main(build_fn: Callable[[], Any] = build, serve_fn: Callable[..., Any] = uvicorn.run) -> None:
    configure_logging()
    log = get_logger("redmen_ops")
    try:
        settings = get_settings()
    except SettingsError as error:
        raise _stop(str(error)) from None
    if not settings.hub_agent_key.get_secret_value():
        raise _stop(NO_KEY)
    try:
        configure_model_access(settings)
    except SettingsError as error:
        raise _stop(str(error)) from None
    try:
        app = build_fn().local_app(settings.public_url)
    except Exception as error:
        log.error("Redmen Ops could not be set up: %s: %s", type(error).__name__, redact(str(error))[:300])
        raise _stop(BAD_SET_UP) from None
    log.info(
        "Redmen Ops is starting on port %s with the %s data source and model %s",
        settings.port,
        settings.data_source,
        settings.model if settings.gemini != "off" else "none (model access off)",
    )
    try:
        serve_fn(app, host=settings.host, port=settings.port, log_config=None, access_log=False)
    except OSError as error:
        log.error("Redmen Ops could not serve: %s: %s", type(error).__name__, redact(str(error))[:300])
        raise _stop(f"Redmen Ops could not start: port {settings.port} is not available.") from None


if __name__ == "__main__":
    main()
