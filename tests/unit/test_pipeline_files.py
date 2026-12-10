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
    assert "push" not in triggers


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


BRANCH_WORKFLOWS = {
    "publish-dev.yml": "dev",
    "promote-stage.yml": "stage",
    "release.yml": "main",
}


def test_branch_workflows_need_checks():
    for name in BRANCH_WORKFLOWS:
        jobs = load_workflow(name)["jobs"]
        assert jobs["checks"]["uses"] == "./.github/workflows/ci.yml", name
        for job_name, job in jobs.items():
            if job_name != "checks":
                assert "checks" in job["needs"], f"{name}: {job_name}"


def test_triggers():
    for name, branch in BRANCH_WORKFLOWS.items():
        triggers = load_workflow(name)["on"]
        assert triggers["push"]["branches"] == [branch], name
    cleanup = load_workflow("cleanup.yml")["on"]
    assert "schedule" in cleanup
    assert "workflow_dispatch" in cleanup


def test_callers_never_cancel_and_use_their_own_group():
    for name in BRANCH_WORKFLOWS:
        concurrency = load_workflow(name)["concurrency"]
        assert concurrency["cancel-in-progress"] is False, name
        assert not concurrency["group"].startswith("ci-"), name


def test_publish_permissions_minimal():
    for name in [*BRANCH_WORKFLOWS, "cleanup.yml"]:
        wf = load_workflow(name)
        assert wf["permissions"] == {"contents": "read"}, name
        for job_name, job in wf["jobs"].items():
            perms = job.get("permissions", {})
            if perms.get("packages") == "write":
                assert job_name in {"build", "promote", "release", "prune"}, f"{name}: {job_name}"
            if perms.get("contents") == "write":
                assert name == "release.yml" and job_name == "release"
    assert "packages" not in load_workflow("ci.yml")["permissions"]
    assert load_workflow("publish-dev.yml")["jobs"]["build"]["permissions"]["packages"] == "write"


def test_release_refuses_existing_tag():
    text = (WORKFLOWS / "release.yml").read_text(encoding="utf-8")
    assert 'git rev-parse -q --verify "refs/tags/v$VERSION"' in text
    assert "exit 1" in text
    assert "release_info.py notes" in text
    assert "find_image.sh" in text
    assert "imagetools create" in text


def test_image_name_read_from_image_env():
    for name in [*BRANCH_WORKFLOWS, "cleanup.yml"]:
        text = (WORKFLOWS / name).read_text(encoding="utf-8")
        assert "deploy/image.env" in text, name
        assert "ghcr.io/liam-moriarty" not in text, name


def test_cleanup_never_touches_releases():
    text = (WORKFLOWS / "cleanup.yml").read_text(encoding="utf-8")
    assert "sha-" in text and "tree-" in text
    for protected in ("v*", "dev", "stage", "latest"):
        assert protected in text
    assert "60" in text


def test_find_image_script_message():
    text = (ROOT / "scripts" / "ci" / "find_image.sh").read_text(encoding="utf-8")
    assert "docker buildx imagetools inspect" in text
    message = "No tested dev build matches this commit. "
    message += "Merge dev into this branch with a merge commit, then try again."
    assert message in text


def test_retag_in_place_without_new_index():
    for name in ("promote-stage.yml", "release.yml"):
        text = (WORKFLOWS / name).read_text(encoding="utf-8")
        assert "imagetools create --prefer-index=false" in text, name


def test_sha_tag_is_twelve_characters():
    text = (WORKFLOWS / "publish-dev.yml").read_text(encoding="utf-8")
    assert "git rev-parse --short=12 HEAD" in text
    assert ":sha-${{ env.SHORT }}" in text
    assert ":sha-${{ github.sha }}" not in text


def test_release_creates_tag_and_release_in_one_call():
    text = (WORKFLOWS / "release.yml").read_text(encoding="utf-8")
    assert 'gh release create "v$VERSION" --target "$GITHUB_SHA"' in text
    assert "git tag" not in text
    assert "git push" not in text


def test_secrets_job_can_read_pull_requests():
    perms = load_workflow("ci.yml")["jobs"]["secrets"]["permissions"]
    assert perms == {"contents": "read", "pull-requests": "read"}


def test_callers_grant_checks_only_what_ci_needs():
    for name in BRANCH_WORKFLOWS:
        perms = load_workflow(name)["jobs"]["checks"]["permissions"]
        assert perms == {"contents": "read", "pull-requests": "read"}, name


def test_publishing_jobs_keep_their_permissions():
    expected = {
        ("publish-dev.yml", "build"): {"contents": "read", "packages": "write"},
        ("promote-stage.yml", "promote"): {"contents": "read", "packages": "write"},
        ("release.yml", "release"): {"contents": "write", "packages": "write"},
    }
    for (name, job), perms in expected.items():
        assert load_workflow(name)["jobs"][job]["permissions"] == perms, name


def test_test_jobs_build_the_tests_image_with_cache():
    jobs = load_workflow("ci.yml")["jobs"]
    for name in ("lint", "types", "tests", "kit-check", "audit"):
        steps = jobs[name]["steps"]
        assert any("docker/setup-buildx-action" in s.get("uses", "") for s in steps), name
        build = next(s for s in steps if "docker/build-push-action" in s.get("uses", ""))
        assert build["with"]["load"] is True
        assert build["with"]["tags"] == "redmen-ops-tests"
        assert build["with"]["cache-from"] == "type=gha,scope=tests"
        assert build["with"]["cache-to"] == "type=gha,mode=max,scope=tests"
        assert "REQUIREMENTS=requirements-dev.txt" in build["with"]["build-args"]
        assert "INSTALL_GIT=1" in build["with"]["build-args"]


def test_dependabot_does_not_raise_python():
    cfg = yaml.safe_load((ROOT / ".github" / "dependabot.yml").read_text(encoding="utf-8"))
    docker = next(u for u in cfg["updates"] if u["package-ecosystem"] == "docker")
    rule = next(i for i in docker["ignore"] if i["dependency-name"] == "python")
    assert set(rule["update-types"]) == {"version-update:semver-minor", "version-update:semver-major"}


def test_find_image_tells_missing_from_unreachable():
    text = (ROOT / "scripts" / "ci" / "find_image.sh").read_text(encoding="utf-8")
    assert "has not finished yet" in text
    assert "Could not reach the image registry" in text
