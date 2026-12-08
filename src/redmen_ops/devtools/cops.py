"""Stand in for COPS: add a new job while the service runs.

Run it as `python -m redmen_ops.devtools.cops "Annual hydrant flow test" --site 3395`. The job is written to
`handed-over-jobs.json` next to the ledger, in Simpro's own shape, issued on the made-up day, with no
technician booked. The made-up reader reads that file on every call, so the Captain's answers hold the job
at once; the job's card comes at the Hub's next look (at most 10 minutes). `--clear` removes every added job.
The tool never calls the Hub: this service makes no outgoing writing call of any kind.

For local testing only: it is never imported by the service, the crews or the Captain. Nothing is written
to Simpro; the file is this service's own made-up data.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from redmen_ops.clock import SYDNEY
from redmen_ops.gateways.factory import get_clock
from redmen_ops.gateways.fixture_simpro import HANDED_OVER_FILE
from redmen_ops.settings import get_settings

DUE_DAYS = 21
_KEEP = ("Type", "Customer", "CustomerContact", "AdditionalContacts", "Site", "SiteContact", "ProjectManager")


def _file() -> Path:
    return get_settings().ledger_path.parent / HANDED_OVER_FILE


def _read(path: Path) -> list[dict[str, Any]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return []
    return [r for r in data if isinstance(r, dict)] if isinstance(data, list) else []


def _made_up_jobs() -> list[dict[str, Any]]:
    path = get_settings().fixture_dir / "simpro" / "jobs.json"
    jobs: list[dict[str, Any]] = json.loads(path.read_text(encoding="utf-8"))
    return jobs


def new_job(name: str, site_id: int, today: date, existing: list[dict[str, Any]]) -> dict[str, Any]:
    """A job record in Simpro's shape at an existing site, issued today, with no technician."""
    made_up = _made_up_jobs()
    like = next((j for j in made_up if j["Site"]["ID"] == site_id), None)
    if like is None:
        known = ", ".join(sorted({f"{j['Site']['ID']} ({j['Site']['Name']})" for j in made_up}))
        raise SystemExit(f"No site {site_id}. Sites: {known}")
    number = max(j["ID"] for j in [*made_up, *existing]) + 1
    return {
        **{key: like[key] for key in _KEEP if key in like},
        "ID": number,
        "Name": name,
        "Description": "",
        "Notes": "",
        "OrderNo": "",
        "DateIssued": today.isoformat(),
        "DueDate": (today + timedelta(days=DUE_DAYS)).isoformat(),
        "DueTime": None,
        "Tags": [],
        "Technicians": [],
        "Stage": "Pending",
        "Status": {"ID": 5, "Name": "Pending", "Color": "#999999"},
        "CustomFields": [],
        "CompletedDate": None,
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m redmen_ops.devtools.cops",
        description="Add a new job with no technician booked, as COPS would.",
    )
    parser.add_argument("name", nargs="?", help="the job's name, for example: Annual hydrant flow test")
    parser.add_argument("--site", type=int, default=3391, help="the number of an existing site")
    parser.add_argument("--clear", action="store_true", help="remove every job added with this tool")
    args = parser.parse_args(argv)
    path = _file()
    if args.clear:
        path.unlink(missing_ok=True)
        print("Removed every added job.")
        return 0
    if not args.name or not args.name.strip():
        parser.error("give the job a name")
    existing = _read(path)
    today = get_clock().now().astimezone(SYDNEY).date()
    job = new_job(args.name.strip()[:120], args.site, today, existing)
    path.parent.mkdir(parents=True, exist_ok=True)
    scratch = path.with_suffix(".tmp")
    scratch.write_text(json.dumps([*existing, job], indent=1) + "\n", encoding="utf-8")
    scratch.replace(path)
    print(f"Job {job['ID']} added: {job['Name']} at {job['Site']['Name']}. No technician booked.")
    print("Redmen Ops can answer about it now. Its card comes at the Hub's next look (at most 10 minutes).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
