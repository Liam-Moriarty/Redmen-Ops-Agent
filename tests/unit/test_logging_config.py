import io
import json
import logging

from pydantic import SecretStr

from redmen_ops.logging_config import configure_logging, get_logger


def test_log_lines_are_redacted(caplog):
    caplog.set_level(logging.INFO)
    get_logger("t").info("contact tom.whelan@harbourstreetdental.example on 0400 555 027 key=%s", "abc")
    assert "@" not in caplog.text
    assert "0400" not in caplog.text
    assert "abc" not in caplog.text


def test_secret_values_are_never_logged(caplog):
    caplog.set_level(logging.INFO)
    get_logger("t2").info("value %s", SecretStr("hunter2-value"))
    assert "hunter2-value" not in caplog.text


def test_log_is_one_json_object_per_line():
    configure_logging()
    root = logging.getLogger()
    handler = next(h for h in root.handlers if getattr(h, "_redmen_ops", False))
    stream = io.StringIO()
    handler.setStream(stream)
    get_logger("t3").warning("hello %s", "world")
    lines = stream.getvalue().splitlines()
    assert len(lines) == 1
    record = json.loads(lines[0])
    assert set(record) >= {"time", "level", "logger", "message"}
    assert (record["level"], record["logger"], record["message"]) == ("WARNING", "t3", "hello world")


def test_configure_logging_twice_adds_one_handler():
    configure_logging()
    configure_logging()
    assert sum(getattr(h, "_redmen_ops", False) for h in logging.getLogger().handlers) == 1
