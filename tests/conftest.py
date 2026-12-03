import os
from collections.abc import Iterator

import pytest

os.environ["REDMEN_OPS_GEMINI"] = "off"
os.environ.pop("GOOGLE_API_KEY", None)
os.environ.pop("GEMINI_API_KEY", None)


@pytest.fixture(autouse=True)
def _fresh_event_cache() -> Iterator[None]:
    from redmen_ops.watch.events import clear_event_cache

    clear_event_cache()
    yield
    clear_event_cache()
