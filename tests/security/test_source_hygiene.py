import ast
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
THIS_FILE = Path(__file__).resolve()

SECRET_PATTERNS = [
    r"AIza[0-9A-Za-z_\-]{35}",
    r"-----BEGIN (RSA |EC )?PRIVATE KEY-----",
    r"(?i)(api[_-]?key|secret|password|token)\s*[:=]\s*['\"][^'\"\s]{12,}['\"]",
]
SENDING_IMPORTS = ["smtplib", "imaplib", "googleapiclient", "sendgrid", "twilio"]


def _git(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603
        ["git", *args],  # noqa: S607
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


def _tracked_files() -> list[Path]:
    out = _git("ls-files", "-z").stdout
    return [ROOT / p for p in out.split("\0") if p]


def _text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        return None


def test_no_secret_in_tracked_files():
    hits = []
    for path in _tracked_files():
        rel = path.relative_to(ROOT).as_posix()
        if rel.startswith("vendor/") or path.resolve() == THIS_FILE or not path.is_file():
            continue
        text = _text(path)
        if text is None:
            continue
        for pattern in SECRET_PATTERNS:
            if re.search(pattern, text):
                hits.append(f"{rel}: {pattern}")
    assert not hits, hits


def test_env_files_are_ignored():
    assert _git("check-ignore", ".env", ".gcloud/x").returncode == 0
    assert _git("check-ignore", ".env.local").returncode == 0
    assert _git("check-ignore", ".env.example").returncode == 1


def test_env_example_has_no_values_for_secrets():
    lines = (ROOT / ".env.example").read_text(encoding="utf-8").splitlines()
    assert "HUB_AGENT_KEY=" in lines


def test_no_sending_library_is_imported():
    found = []
    for path in (ROOT / "src").rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            names: list[str] = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module]
            found += [n for n in names if n.split(".")[0] in SENDING_IMPORTS]
    assert not found, found


KIT = "redadair_hub_agent"
KIT_OUTBOUND = {"wake", "start_crew", "hub_tool", "offer_request"}
SENDING_CALLS = {"send", "message"}


def _kit_outbound_uses(tree: ast.AST) -> list[str]:
    """Every use of the kit's outbound names: imported from the kit, read as an attribute, or `.send(` /
    `.message(` called on anything."""
    found: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] == KIT:
            found += [a.name for a in node.names if a.name in KIT_OUTBOUND | SENDING_CALLS or a.name == "*"]
        elif isinstance(node, ast.Attribute) and node.attr in KIT_OUTBOUND:
            found.append(node.attr)
        elif (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr in SENDING_CALLS
        ):
            found.append(f".{node.func.attr}(")
    return found


def test_no_module_uses_the_kits_outbound_calls():
    hits = []
    for path in (ROOT / "src" / "redmen_ops").rglob("*.py"):
        uses = _kit_outbound_uses(ast.parse(path.read_text(encoding="utf-8")))
        hits += [f"{path.relative_to(ROOT).as_posix()}: {u}" for u in uses]
    assert not hits, hits


def test_the_outbound_check_sees_each_form():
    sample = (
        "from redadair_hub_agent import wake, request_crew\n"
        "import redadair_hub_agent as kit\n"
        "kit.start_crew('x')\n"
        "client.send(b'x')\n"
        "inbox.message('x')\n"
        "kit.hub_tool\n"
    )
    assert sorted(_kit_outbound_uses(ast.parse(sample))) == sorted(
        ["wake", "start_crew", ".send(", ".message(", "hub_tool"]
    )


def test_no_ai_attribution_in_source():
    bad = []
    for folder in ("src", "tests"):
        for path in (ROOT / folder).rglob("*.py"):
            if path.resolve() == THIS_FILE:
                continue
            text = path.read_text(encoding="utf-8")
            if "Co-Authored-By" in text or "Generated with" in text:
                bad.append(path.name)
    assert not bad, bad
