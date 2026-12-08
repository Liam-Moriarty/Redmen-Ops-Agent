"""The live tests call the real model. They are skipped unless REDMEN_OPS_LIVE=1."""

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from helpers import deps_at

from redmen_ops.deps import set_deps
from redmen_ops.settings import SettingsError, configure_model_access, get_settings, reset_settings

HERE = Path(__file__).parent
LIVE = os.environ.get("REDMEN_OPS_LIVE") == "1"
SKIP_REASON = "live tests call the real model: set REDMEN_OPS_LIVE=1 (see docs/test-results.md)"


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    for item in items:
        if HERE in Path(str(item.path)).parents:
            item.add_marker(pytest.mark.live)
            if not LIVE:
                item.add_marker(pytest.mark.skip(reason=SKIP_REASON))


@pytest.fixture(autouse=True)
def _live_world() -> Iterator[None]:
    """The made-up records at a fixed made-up time, and Vertex access checked before any call."""
    if os.environ.get("REDMEN_OPS_GEMINI") != "vertex":
        pytest.fail("Set REDMEN_OPS_GEMINI=vertex to run the live tests (they need the real model).")
    reset_settings()
    try:
        configure_model_access(get_settings())
    except SettingsError as error:
        pytest.fail(f"Model access is not ready: {error}. Sign in with scripts\\gcloud-login.ps1 first.")
    set_deps(deps_at("10:30"))
    yield
    set_deps(None)
    reset_settings()
