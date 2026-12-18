"""Play what the Hub's looks would do, once, and print the cards as plain text.

Run it as `python -m redmen_ops.devtools.play`. For each of the six crews it reads the crew's look
(`find()`), then runs the crew for every job reference not played before, as the Hub does. What was played is
kept in `played.json` next to the ledger, so a second run plays only what is new. `--reset` forgets what was
played (the ledger is not touched); `--crew <key>` plays one crew.

For local testing only: it is never imported by the service, the crews or the Captain. No model is called
unless a crew needs one (the service report writer); with `REDMEN_OPS_GEMINI=off` that crew posts its
"Could not finish" card instead.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from redadair_hub_agent import CrewJob

from redmen_ops.clock import SYDNEY
from redmen_ops.crews import (
    client_notice,
    field_notes,
    job_board,
    scheduling,
    service_report,
    visit_watch,
)
from redmen_ops.deps import Deps, get_deps
from redmen_ops.devtools.collect import collect_cards
from redmen_ops.domain.job_ref import BOOKED_EARLIER
from redmen_ops.drafting.review_loop import AdkRunner
from redmen_ops.logging_config import configure_logging
from redmen_ops.settings import configure_model_access, get_settings

CREWS: dict[str, Any] = {
    "visit-watch": visit_watch,
    "client-notice": client_notice,
    "field-notes": field_notes,
    "service-report": service_report,
    "job-board": job_board,
    "scheduling": scheduling,
}
PLAYED_FILE = "played.json"
INDENT = "    "


async def _model_is_off(*args: Any, **kwargs: Any) -> str:
    raise RuntimeError("model access is off")


def _play_file() -> Path:
    return get_settings().ledger_path.parent / PLAYED_FILE


def _read_played(path: Path) -> dict[str, list[str]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return {}
    return {k: [str(x) for x in v] for k, v in data.items()} if isinstance(data, dict) else {}


def _write_played(path: Path, played: dict[str, list[str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(played, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def format_card(card: dict[str, Any]) -> str:
    """A card as plain text: title, facts, buttons, and the text of each file."""
    ident = f" [{card['id']}]" if card.get("id") else ""
    lines = [f"== {card['title']}{ident}"]
    lines.extend(f"{INDENT}{f['label']}: {f['value']}" for f in card.get("facts", []))
    buttons = [str(a["label"]) for a in card.get("actions", [])]
    if buttons:
        lines.append(f"{INDENT}Buttons: " + " | ".join(buttons))
    for entry in card.get("files", []):
        lines.append(f"{INDENT}File: {entry['name']}")
        if not entry["name"].endswith(".txt"):
            continue  # a photo: its name is enough here
        text = base64.b64decode(entry["b64"]).decode("utf-8", errors="replace")
        lines.extend(f"{INDENT}{INDENT}{line}".rstrip() for line in text.splitlines())
    return "\n".join(lines)


async def _play_crew(key: str, deps: Deps, played: dict[str, list[str]]) -> tuple[int, int]:
    """Run the crew for each new job reference; print the cards. Returns (new jobs, cards)."""
    crew = CREWS[key]
    seen = set(played.get(key, []))
    jobs = cards_made = 0
    if key in (job_board.KEY, scheduling.KEY):
        # this tool is never the Hub's first look: play the morning cards and the waiting jobs straight away
        deps.ledger.earlier_finds(key)
    for item in await crew.find():
        ref = item["job"]
        if ref in seen or ref.endswith(f":{BOOKED_EARLIER}"):  # the tool has no first look to make up for
            continue
        seen.add(ref)
        played[key] = sorted(seen)
        jobs += 1
        job = CrewJob(crew=key, job=ref, input={}, who={"name": "staff"}, kind="crew_job")
        result, cards = await collect_cards(crew.run, job)
        cards_made += len(cards)
        for card in cards:
            print(format_card(card))
        if not cards:
            print(f"-- {key} {ref}: {result.why or result.outcome}")
    return jobs, cards_made


async def play(selected: Sequence[str], *, reset: bool) -> int:
    settings = get_settings()
    configure_logging()
    configure_model_access(settings)
    if settings.gemini == "off":
        off: AdkRunner = _model_is_off
        client_notice.set_runner(off)
        service_report.set_runner(off)
    deps = get_deps()
    now = deps.clock.now().astimezone(SYDNEY)
    print(f"{now.date().isoformat()} {now:%H:%M}")
    path = _play_file()
    if reset:
        path.unlink(missing_ok=True)
    played = _read_played(path)
    counts: list[str] = []
    total = 0
    for key in selected:
        jobs, cards = await _play_crew(key, deps, played)
        total += jobs
        counts.append(f"{key} {jobs} new, {cards} cards")
    if selected:
        _write_played(path, played)
    if total == 0:
        print("Nothing new to play.")
    print("Played: " + "; ".join(counts))
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m redmen_ops.devtools.play",
        description="Play what the crews would do now and print their cards.",
    )
    parser.add_argument("--reset", action="store_true", help="forget what was played (the ledger is kept)")
    parser.add_argument("--crew", choices=sorted(CREWS), help="play one crew only")
    args = parser.parse_args(argv)
    selected = [args.crew] if args.crew else list(CREWS)
    return asyncio.run(play(selected, reset=args.reset))


if __name__ == "__main__":
    raise SystemExit(main())
