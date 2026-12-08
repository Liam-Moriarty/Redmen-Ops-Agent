import os
from collections.abc import Iterator

import pytest

# Tests never reach a model, except the live ones: they keep "vertex" only when asked for on both counts.
_LIVE = os.environ.get("REDMEN_OPS_LIVE") == "1" and os.environ.get("REDMEN_OPS_GEMINI") == "vertex"
os.environ["REDMEN_OPS_GEMINI"] = "vertex" if _LIVE else "off"
os.environ.pop("GOOGLE_API_KEY", None)
os.environ.pop("GEMINI_API_KEY", None)


@pytest.fixture(autouse=True)
def _no_log_handler_left_behind() -> Iterator[None]:
    """Remove any root log handler a test added.

    `configure_logging()` attaches a handler to the stream that is `sys.stderr` at that moment. Under pytest
    that is a captured stream, which is closed when the test ends; a handler left on it makes the next test
    that touches it fail with "I/O operation on closed file".
    """
    import logging

    root = logging.getLogger()
    before, level = list(root.handlers), root.level
    yield
    for handler in list(root.handlers):
        if handler not in before:
            root.removeHandler(handler)
    root.setLevel(level)


@pytest.fixture(autouse=True)
def _fresh_event_cache() -> Iterator[None]:
    from redmen_ops.watch.events import clear_event_cache

    clear_event_cache()
    yield
    clear_event_cache()
