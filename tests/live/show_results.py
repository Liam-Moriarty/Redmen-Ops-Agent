"""Print the recorded answers of a live run per case, in plain text, so a person can read them.

Run: docker compose run --rm tests python -m tests.live.show_results tests/live/results/<timestamp>.jsonl
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


def render(path: Path) -> str:
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    out: list[str] = []
    for case in sorted({r["case"] for r in rows}):
        out.append(f"=== Case {case} ===")
        for run in sorted({r["run"] for r in rows if r["case"] == case}):
            out.append(f"--- run {run} ---")
            for r in (r for r in rows if r["case"] == case and r["run"] == run):
                out.append(f"[turn {r['turn']}, {r['seconds']} s] Person: {r['message']}")
                out.append(f"Redmen Ops: {r['answer']}")
                if r["problems"]:
                    out.append("Automated check: FAILED - " + "; ".join(r["problems"]))
            if not any(r["problems"] for r in rows if r["case"] == case and r["run"] == run):
                out.append("Automated check: passed")
    return "\n".join(out)


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        sys.stdout.write("Usage: python -m tests.live.show_results <file.jsonl>\n")
        return 2
    sys.stdout.write(render(Path(argv[1])) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
