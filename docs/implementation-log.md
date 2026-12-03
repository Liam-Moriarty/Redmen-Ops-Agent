# Implementation log

Unfiltered record of the build: what was made, what differed from the plan, what failed. One entry per task, in
this format:

```markdown
## Task N: <name> (<date>)

**Built:** what now exists, file by file.
**Changed from the plan:** every difference and why, or "Nothing".
**Did not work:** what was tried and failed, with the error text.
**Decisions taken while building:** each one, with the reason.
**Test output:** the last lines of the test run, pasted.
**Still open:** anything left for later, with the task that owns it.
```

## Task 1: Project skeleton, tooling, secrets hygiene and the documentation log (2026-12-03)

**Built:**
- Ignore and attribute files: `.gitignore`, `.gitattributes`, `.dockerignore`, `.env.example`.
- Tooling: `pyproject.toml` (pytest, ruff, mypy), `.pre-commit-config.yaml`, `.github/workflows/ci.yml`.
- Containers: `Dockerfile`, `docker-compose.yml` (services `redmen-ops` and `tests`), `requirements.txt` (13 runtime
  pins), `requirements-dev.txt` (pytest, pytest-asyncio, ruff 0.17.6, mypy 2.4.1, pip-audit 2.10.1).
- `scripts/gcloud-login.ps1`, copied from the starter project (it writes to this project's `.gcloud`).
- `src/redmen_ops/__init__.py`; `vendor/redadair_hub_agent/` (kit `.py` files, unedited) and `vendor/KIT_VERSION`.
- Tests: `tests/conftest.py`, `tests/security/test_source_hygiene.py` (5 tests), `tests/contract/test_kit_copy.py`.
- Documents: `README.md`, `CHANGELOG.md`, `docs/adr/0001` to `0003`, this log. `CLAUDE.md`: status, two-phase table,
  Phase 1 email rule replaced by "no email at all".

**Changed from the plan:**
- `[tool.ruff] extend-exclude` is `["vendor", "docs"]`, not only `["vendor"]`: ruff 0.17 formats Markdown code
  blocks, and the plan file has a pseudo-code block that does not parse, so `ruff format --check .` failed.
- The `tests` service builds with a second build argument `INSTALL_GIT=1` (not in the plan): the hygiene tests call
  `git`, and python:3.12-slim has none. The runtime image has no git.
- `.gitignore` also lists `.superpowers/` (scratch folder).
- `test_env_files_are_ignored` also checks `.env.local` is ignored and `.env.example` is not.

**Did not work:**
- The first `pip install --user ruff mypy pip-audit` in one command showed no pip-audit in the list; installing it on
  its own worked (pip-audit 2.10.1). No error text was captured; versions were pinned from the separate install.
- `ruff format --check .` first reported "1 file would be reformatted" for the plan Markdown file (fixed above).

**Decisions taken while building:**
- Tracked binary files (the two PNGs and PDFs) are skipped by the secret scan because they do not decode as text.
  `image.png` is already tracked in git although `.gitignore` lists it; ignoring does not untrack it. Left as is.
- The secret scan reads `git ls-files`, so it only checks tracked files, as the plan says.
- `requirements-dev.txt` is copied into the image so one Dockerfile serves both builds.

**Test output:**
RED (with `vendor/KIT_VERSION` and `.env.example` removed): `2 failed, 4 passed`.
GREEN: `6 passed in 0.53s`. `ruff check .`: All checks passed. `ruff format --check .`: 7 files already formatted.
`mypy src`: Success: no issues found in 1 source file.

**Still open:**
- The `redmen-ops` compose service cannot start until the module exists (Task owning `__main__`).
- pre-commit hook versions (`ruff-pre-commit` v0.14.0, gitleaks v8.28.0) are not checked against the dev pins.
- Whether `image.png` should be removed from git is Fernando's call.
