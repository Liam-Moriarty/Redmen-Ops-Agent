"""The ADK test entry point: the app folder, the play tool's isolation, and the compose service."""

import ast
import importlib
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
APPS = ROOT / "adk_apps"
SRC = ROOT / "src" / "redmen_ops"


def test_the_app_folder_has_the_two_files_and_nothing_else() -> None:
    files = sorted(p.relative_to(APPS).as_posix() for p in APPS.rglob("*.py"))
    assert files == ["redmen_ops/__init__.py", "redmen_ops/agent.py"]
    assert [p.name for p in APPS.iterdir() if p.name != "__pycache__"] == ["redmen_ops"]
    assert (APPS / "redmen_ops" / "__init__.py").read_text(encoding="utf-8").startswith("from . import agent")


def test_the_root_agent_is_the_captain(monkeypatch: pytest.MonkeyPatch) -> None:
    from redmen_ops.captain.tools import READ_TOOLS
    from redmen_ops.guardrails.callbacks import guard_answer, guard_tool_call, screen_person_text

    monkeypatch.syspath_prepend(str(ROOT))
    for name in [m for m in sys.modules if m == "adk_apps" or m.startswith("adk_apps.")]:
        del sys.modules[name]  # import it fresh, with the model off (conftest)
    module = importlib.import_module("adk_apps.redmen_ops.agent")
    agent = module.root_agent
    assert agent.name == "redmen_ops"
    assert list(agent.tools) == list(READ_TOOLS) and len(agent.tools) == 10
    assert agent.before_model_callback[0] is screen_person_text
    assert agent.before_tool_callback is guard_tool_call
    assert agent.after_model_callback is guard_answer
    assert not agent.sub_agents


def _imports(path: Path) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            names.add(module)
            names.update(f"{module}.{a.name}" for a in node.names)
    return names


def test_the_test_tools_are_imported_by_nothing_outside_devtools() -> None:
    offenders = []
    for path in SRC.rglob("*.py"):
        if "devtools" in path.relative_to(SRC).parts:
            continue
        if any(
            n.startswith("redmen_ops.devtools.play") or n.startswith("redmen_ops.devtools.collect")
            for n in _imports(path)
        ):
            offenders.append(path.name)
    assert offenders == []


def test_the_app_and_the_crews_do_not_pull_in_the_play_tool() -> None:
    import subprocess

    code = (
        "import sys, redmen_ops.app, redmen_ops.captain.agent;"
        "print(any(m.startswith('redmen_ops.devtools') for m in sys.modules))"
    )
    out = subprocess.run(  # noqa: S603
        [sys.executable, "-c", code], capture_output=True, text=True, cwd=ROOT, check=True
    ).stdout
    assert out.strip() == "False"


def test_the_app_loads_the_way_adk_web_loads_it() -> None:
    """ADK puts the app folder first on the path, so `redmen_ops` is the app, not the service package."""
    import subprocess

    code = (
        "import sys; sys.path.insert(0, 'adk_apps'); import redmen_ops;"
        "print(redmen_ops.agent.root_agent.name, len(redmen_ops.agent.root_agent.tools))"
    )
    out = subprocess.run(  # noqa: S603
        [sys.executable, "-c", code], capture_output=True, text=True, cwd=ROOT, check=True
    ).stdout
    assert out.strip() == "redmen_ops 10"


def _adk_service() -> str:
    text = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    match = re.search(r"^  adk:\n((?:    .*\n|\n)+)", text, re.MULTILINE)
    assert match, "the compose file has no adk service"
    return match.group(1)


def test_the_adk_service_is_loopback_only_read_only_and_not_started_by_default() -> None:
    service = _adk_service()
    assert re.search(r'profiles: \["adk"\]', service)
    ports = re.findall(r'^\s+- "([^"]*:\d+:\d+)"', service, re.MULTILINE)
    assert ports == ["127.0.0.1:8031:8000"]
    assert re.search(r"^    read_only: true$", service, re.MULTILINE)
    assert "./.gcloud:/gcloud:ro" in service and "ledger:/data" in service
    assert "no-new-privileges:true" in service and "- ALL" in service
    assert "adk web --host 0.0.0.0 --port 8000 /app/adk_apps" in service
    assert re.search(r"required: false", service)


def test_the_image_carries_the_app_folder_and_ruff_covers_it() -> None:
    assert "COPY adk_apps ./adk_apps" in (ROOT / "Dockerfile").read_text(encoding="utf-8")
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert (
        "extend-exclude" in pyproject
        and "adk_apps" not in pyproject.split("extend-exclude")[1].split("\n")[0]
    )
