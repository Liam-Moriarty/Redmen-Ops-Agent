"""Move the made-up clock by hand: `python -m redmen_ops.devtools.clock +45 | reset | show`."""

from __future__ import annotations

import os
import re
import sys
from collections.abc import Sequence
from pathlib import Path

from redmen_ops.clock import OffsetClock

DEFAULT_STATE_FILE = "/data/clock-offset.txt"
USAGE = "usage: python -m redmen_ops.devtools.clock +MINUTES | reset | show"


def _state_file() -> Path:
    return Path(os.environ.get("REDMEN_OPS_CLOCK_FILE", DEFAULT_STATE_FILE))


def main(argv: Sequence[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 1:
        print(USAGE, file=sys.stderr)
        return 2
    command, path = args[0], _state_file()
    clock = OffsetClock(path)
    if command == "reset":
        path.write_text("0\n", encoding="utf-8")
        print("clock offset: 0 minutes")
    elif command == "show":
        now = clock.now().isoformat(timespec="minutes")
        print(f"clock offset: {clock.offset_minutes()} minutes; time now: {now}")
    elif re.fullmatch(r"[+-]?\d+", command):
        total = clock.offset_minutes() + int(command)
        path.write_text(f"{total}\n", encoding="utf-8")
        print(f"clock offset: {total} minutes")
    else:
        print(USAGE, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
