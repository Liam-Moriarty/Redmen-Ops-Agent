"""Move the made-up clock by hand: `python -m redmen_ops.devtools.clock +45 | reset | show`."""

from __future__ import annotations

import os
import re
import sys
from collections.abc import Sequence

from redmen_ops.clock import OffsetClock
from redmen_ops.gateways.factory import clock_file, made_up_start, read_anchor, today_in_sydney
from redmen_ops.settings import load_settings

USAGE = "usage: python -m redmen_ops.devtools.clock +MINUTES | reset | show"


def _made_up_clock() -> OffsetClock:
    """The clock the service uses: 07:00 on the replay day for a Simpro UAT replay, else on the kept made-up
    day (today before the first start), plus the offset. Reads only: it never writes the made-up day."""
    settings = load_settings(os.environ)
    anchor = settings.replay_day if settings.data_source == "simpro_uat" else None
    anchor = anchor or read_anchor(settings.ledger_path.parent) or today_in_sydney()
    return OffsetClock(clock_file(), start=made_up_start(anchor))


def main(argv: Sequence[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 1:
        print(USAGE, file=sys.stderr)
        return 2
    command, path = args[0], clock_file()
    clock = OffsetClock(path)
    if command == "reset":
        path.write_text("0\n", encoding="utf-8")
        print("clock offset: 0 minutes")
    elif command == "show":
        made_up = _made_up_clock()
        now = made_up.now().isoformat(timespec="minutes")
        print(f"clock offset: {made_up.offset_minutes()} minutes; made-up time now: {now}")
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
