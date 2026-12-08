"""The Captain for `adk web`, so it can be tried on ADK's own screen before it is connected to the Hub."""

import sys
from pathlib import Path

import redmen_ops as _package

# ADK puts this folder first on the import path, and its name is the app's name, so under `adk web` the name
# `redmen_ops` means this folder, not the service package. Let this package also look in the service package's
# folder, so `redmen_ops.captain` and the rest are found. Nothing changes when the service package is already
# the one imported (the tests).
for _entry in sys.path:
    _service = Path(_entry) / "redmen_ops"
    if (_service / "captain").is_dir() and _service not in map(Path, _package.__path__):
        _package.__path__.append(str(_service))

from redmen_ops.captain.agent import build_captain  # noqa: E402
from redmen_ops.logging_config import configure_logging  # noqa: E402
from redmen_ops.settings import configure_model_access, get_settings  # noqa: E402

configure_logging()
configure_model_access(get_settings())

root_agent = build_captain()
