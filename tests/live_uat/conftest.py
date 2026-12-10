"""The live Simpro UAT read reaches the real server. It is skipped unless REDMEN_OPS_LIVE_UAT=1, and it is kept
out of the default run with the `live` mark. It never calls the model."""

import os
from pathlib import Path

import pytest

HERE = Path(__file__).parent
LIVE_UAT = os.environ.get("REDMEN_OPS_LIVE_UAT") == "1"
SKIP_REASON = (
    "the live UAT read reaches Simpro UAT: set REDMEN_OPS_LIVE_UAT=1 and the two settings (docs/runbook.md)"
)


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    for item in items:
        if HERE in Path(str(item.path)).parents:
            item.add_marker(pytest.mark.live)
            if not LIVE_UAT:
                item.add_marker(pytest.mark.skip(reason=SKIP_REASON))
