import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS = ROOT / ".github" / "workflows"
IGNORED_ADVISORIES = {"CVE-2026-114603", "CVE-2026-126360"}
IMAGE_ENV = "REDMEN_OPS_IMAGE=ghcr.io/liam-moriarty/redmen-ops"


def load_workflow(name: str) -> dict:
    """Load a workflow file; PyYAML reads the key `on` as True, so it is mapped back to "on"."""
    data = yaml.safe_load((WORKFLOWS / name).read_text(encoding="utf-8"))
    if True in data:
        data["on"] = data.pop(True)
    return data


def all_workflow_files() -> list[Path]:
    return sorted(WORKFLOWS.glob("*.yml"))


def test_ci_has_all_check_jobs():
    jobs = load_workflow("ci.yml")["jobs"]
    expected = {"lint", "types", "tests", "kit-check", "audit", "secrets", "image-scan", "branch-flow"}
    assert expected <= set(jobs)


def test_ci_is_reusable():
    triggers = load_workflow("ci.yml")["on"]
    assert "workflow_call" in triggers
    assert "pull_request" in triggers
    assert set(triggers["push"]["branches-ignore"]) == {"dev", "stage", "main"}


def test_ci_concurrency_and_branch_flow_only_on_pull_requests():
    wf = load_workflow("ci.yml")
    assert wf["concurrency"]["group"] == "ci-${{ github.ref }}"
    assert "github.event_name == 'pull_request'" in wf["jobs"]["branch-flow"]["if"]


def test_every_action_pinned_to_sha():
    files = all_workflow_files()
    assert files
    for path in files:
        for line in path.read_text(encoding="utf-8").splitlines():
            match = re.match(r"\s*-?\s*uses:\s*(\S+)", line)
            if not match or match.group(1).startswith("./"):
                continue
            assert re.search(r"@[0-9a-f]{40}$", match.group(1)), (
                f"{path.name}: {match.group(1)} is not pinned to a commit"
            )


def test_every_workflow_sets_permissions():
    for path in all_workflow_files():
        assert "permissions" in load_workflow(path.name), path.name


def test_audit_ignores_exactly_two():
    text = (WORKFLOWS / "ci.yml").read_text(encoding="utf-8")
    assert set(re.findall(r"--ignore-vuln\s+(\S+)", text)) == IGNORED_ADVISORIES


def test_trivyignore_only_known():
    lines = (ROOT / ".trivyignore").read_text(encoding="utf-8").splitlines()
    entries = {ln.strip() for ln in lines if ln.strip() and not ln.strip().startswith("#")}
    assert entries <= IGNORED_ADVISORIES


def test_image_env_single_line():
    assert (ROOT / "deploy" / "image.env").read_text(encoding="utf-8").strip() == IMAGE_ENV


def test_branch_flow_rules():
    script = "\n".join(s.get("run", "") for s in load_workflow("ci.yml")["jobs"]["branch-flow"]["steps"])
    assert "Changes reach stage only from dev" in script
    assert "Changes reach main only from stage" in script
    assert '"stage"' in script and '"dev"' in script and '"main"' in script


def test_dependabot_targets_dev():
    cfg = yaml.safe_load((ROOT / ".github" / "dependabot.yml").read_text(encoding="utf-8"))
    ecosystems = {u["package-ecosystem"]: u for u in cfg["updates"]}
    assert {"github-actions", "docker"} <= set(ecosystems)
    for update in cfg["updates"]:
        assert update["target-branch"] == "dev"
        assert update["schedule"]["interval"] == "weekly"
