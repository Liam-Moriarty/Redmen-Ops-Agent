import os
import subprocess
import sys
from pathlib import Path


def test_the_kits_own_check_says_ready(tmp_path: Path) -> None:
    env = {
        **os.environ,
        "HUB_AGENT_KEY": "any-key-for-the-check",
        "REDMEN_OPS_GEMINI": "off",
        "REDMEN_OPS_LEDGER_PATH": str(tmp_path / "ledger.sqlite3"),
        "REDMEN_OPS_CLOCK_FILE": str(tmp_path / "clock.txt"),
    }
    out = subprocess.run(
        [sys.executable, "-m", "redadair_hub_agent.check", "redmen_ops.app:build", "--finders"],
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    print(out.stdout)
    assert out.returncode == 0, out.stdout + out.stderr
    assert "READY TO DEPLOY" in out.stdout
    assert "FIX " not in out.stdout
    for crew in ("visit-watch", "client-notice", "field-notes", "service-report"):
        assert f"look '{crew}' find() returned" in out.stdout
