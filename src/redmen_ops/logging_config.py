"""JSON log lines with personal data and secrets removed."""

from __future__ import annotations

import json
import logging
import re
import sys
from datetime import UTC, datetime

from pydantic import SecretStr

# TODO(task-5): use guardrails.redact.redact
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_PHONE = re.compile(r"(?<![\w])\+?\d[\d ()-]{7,}\d")
_SECRET = re.compile(
    r"(?i)(\w*(?:key|token|secret|password|authorization)\w*)"
    r"([\"']?\s*[=:]\s*[\"']?)(?:bearer\s+)?[^\s\"',;}]+"
)


def _redact(text: str) -> str:
    text = _EMAIL.sub("[email removed]", text)
    text = _PHONE.sub("[phone removed]", text)
    return _SECRET.sub(r"\1\2[removed]", text)


def _plain(value: object) -> object:
    return "[secret]" if isinstance(value, SecretStr) else value


class RedactingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.args, tuple):
            record.args = tuple(_plain(a) for a in record.args)
        elif isinstance(record.args, dict):
            record.args = {k: _plain(v) for k, v in record.args.items()}
        try:
            message = record.getMessage()
        except Exception:
            message = str(record.msg)
        record.msg = _redact(message)
        record.args = None
        return True


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "time": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "message": _redact(record.getMessage()),
        }
        if record.exc_info:
            entry["error"] = record.exc_info[0].__name__ if record.exc_info[0] else "Error"
        return json.dumps(entry)


def configure_logging() -> None:
    root = logging.getLogger()
    if any(getattr(h, "_redmen_ops", False) for h in root.handlers):
        return
    handler = logging.StreamHandler(sys.stderr)
    handler._redmen_ops = True  # type: ignore[attr-defined]
    handler.setFormatter(JsonFormatter())
    handler.addFilter(RedactingFilter())
    root.addHandler(handler)
    root.setLevel(logging.INFO)


def get_logger(name: str) -> logging.Logger:
    logger = logging.getLogger(name)
    if not any(isinstance(f, RedactingFilter) for f in logger.filters):
        logger.addFilter(RedactingFilter())
    return logger
