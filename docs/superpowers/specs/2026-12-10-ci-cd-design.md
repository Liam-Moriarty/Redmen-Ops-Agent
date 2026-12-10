# CI/CD for Redmen Ops - design

Date: 10 Dec 2026. Branch: `feat/ci-cd-config`. Status: waiting for Fernando's approval.

## Why

Redmen Ops is checked by a CI workflow today, but nothing is packaged or deployed: the container is built by hand on
Fernando's PC and connected to the Hub sandbox. Fernando wants a production-ready pipeline that:

- checks every change before it can be merged;
- packages each tested change as a versioned container image;
- runs three fully separate environments (dev, stage, production) so a broken change in one never touches another;
- can move to Google Cloud later (Phase 2) with a small, known change.

## Goals

1. Every pull request into `dev`, `stage` or `main` runs the full set of checks. Nothing is ever published from a
   commit whose checks failed. (GitHub cannot block the merge itself on this repository's plan; see "Free plan" below.)
2. Code merged into `dev` is built once into an image and saved to the GitHub Container Registry (GHCR).
3. The same image, not a rebuild, is promoted to `stage` and then to `main`.
4. A merge into `main` publishes a numbered release (`v0.x.y`) as a git tag, a GitHub release and an image tag.
5. One command on the PC deploys or rolls back any environment: `scripts/deploy.ps1 <dev|stage|main> [-Version <tag>]`.
6. Dev, stage and main run side by side on the PC, each with its own port, settings file, Hub agent key and saved data.
7. Moving the images to Google Artifact Registry later means changing one setting and the sign-in step.

## Non-goals

- No deployment to Google Cloud now: there is no Google Cloud project yet.
- No automatic deploy onto the PC. GitHub never reaches into the PC (no self-hosted runner), because the PC holds the
  Google sign-in and the Simpro UAT key, which also reads live Simpro, Xero and Gmail.
- The live break tests are not run in CI: they need Fernando's Google sign-in and a person reading the answers, and
  company policy forbids Gemini API keys.
- No change to the app's behaviour. The pipeline does not change what Redmen Ops does, only how it is checked, shipped
  and run.
- No work on, and no merge of, `feat/scheduling-and-notice-timing` (Fernando, 10 Dec).
- The Hub's own registration of agents and its "Check for changes / Apply" step stay manual.

## Anti-goals (would make this a failure even if it works)

- Any secret (`.env*`, `.gcloud`, a Hub key, a Simpro key) inside an image, a log, an artifact or git.
- An image running on stage or main that is not byte-for-byte the one that passed the checks.
- A release that silently overwrites an existing version.
- Environments sharing a ledger, a key or a port.
- Anything that sends email or writes to Simpro or Redadair Forms. The Phase 1 hard rules stay in force in every
  environment.

## Constraints

- Repository: `Liam-Moriarty/Redmen-Ops-Agent` (private). Long-lived branches: `dev` → `stage` → `main`. `main` is
  production. There is no `prod` or `staging` branch (CLAUDE.md's "main, staging, prod" is replaced by this).
- Claude may push feature branches here but never to `dev`, `stage` or `main`, and never merges.
- Python runs in containers only (3.12). The Dockerfile and `docker-compose.yml` already exist and stay the local build
  and test path.
- The current checks stay as they are: ruff lint, ruff format check, mypy, pytest (live tests skipped), pip-audit with
  the two named `opentelemetry-api` exceptions (`CVE-2026-114603`, `CVE-2026-126360`), gitleaks.
- `.gitignore` and `.dockerignore` already keep `.env`, `.env.*` and `.gcloud` out. New example files must be
  un-ignored explicitly (`!.env.*.example`).
- The Hub reaches the agent at `http://host.docker.internal:<port>/a2a`.

## Approaches considered

| | Approach | Trade-off | Chosen |
|---|---|---|---|
| A | GitHub checks and builds; the image is saved to a registry; one command on the PC pulls and restarts it | One manual command per deploy; GitHub never touches the PC; every version is kept, so rollback is easy; carries over to Google Cloud | **Yes** |
| B | A self-hosted GitHub runner on the PC deploys on merge | Fully automatic, but any workflow code runs on the PC next to the Google sign-in and the Simpro UAT key; only works while the PC is on | No |
| C | Checks only; build on the PC as today | Simplest, but not CD: nothing is packaged or versioned | No |

**Registry:** GHCR now, chosen by Fernando. Docker Hub was rejected (private images limited on the free plan, a second
account and token to manage, pull limits). Google Artifact Registry is the company standard in the Hub's build guide
(`cp-cr-sandbox/.claude/skills/workflow-to-agentic/references/phase-guide-p3-p8.md`, step P4), but there is no Google
Cloud project yet. It replaces GHCR in Phase 2.

## Decided by Fernando

1. Approach A on GHCR.
2. Branches `dev`, `stage`, `main` (`main` = production).
3. Three separate environments running side by side.
4. Data per environment: dev on made-up records (`fixture`); stage and main on Simpro UAT. Main moves to live Simpro
   only when that is allowed; then only `.env.main` changes. **For now all three run on made-up records** (Fernando,
   10 Dec), because the Simpro UAT reader is not merged yet; stage and main switch to `simpro_uat` by a one-line change
   in their `.env` once it is.
5. Fernando sets the version number (in `pyproject.toml` and `CHANGELOG.md`); the release step fails if that version
   was already released. (Where the change is made: see "Calls made after the builder check", 1.)
6. Build once, promote the same image.
7. Keep the existing checks; add an image security scan and the Hub kit's own check.
8. **No separate hotfix route** (Fernando, 10 Dec). Every change goes `dev` → `stage` → `main`. A broken production is
   rolled back with `deploy.ps1 main -Version <older release>`; the fix then follows the normal flow.
9. **The repository is on Fernando's personal GitHub account, free plan**, not on an organisation yet.

## The design

### Environments

| | dev | stage | main (production) |
|---|---|---|---|
| Image tag | `dev` | `stage` | `v0.x.y` (and `latest`) |
| Port on the PC | 8050 | 8040 | 8030 (unchanged) |
| Settings file | `.env.dev` | `.env.stage` | `.env.main` |
| Template in git | `.env.dev.example` | `.env.stage.example` | `.env.main.example` |
| Data source (now) | `fixture` | `fixture` | `fixture` |
| Data source (once the UAT reader is merged) | `fixture` | `simpro_uat` | `simpro_uat` |
| Hub agent | its own, own `HUB_AGENT_KEY` | its own | its own (the existing one) |
| Compose project | `redmen-ops-dev` | `redmen-ops-stage` | `redmen-ops-main` |
| Ledger volume | `redmen-ops-dev_ledger` | `redmen-ops-stage_ledger` | `redmen-ops-main_ledger` |
| Public URL | `http://host.docker.internal:8050/a2a` | `...:8040/a2a` | `...:8030/a2a` |

Every container keeps today's hardening: read-only file system, `/tmp` in memory, all capabilities dropped,
`no-new-privileges`, port bound to `127.0.0.1` only, `.gcloud` mounted read-only, the health check on `/a2a/card`.

The app on `dev` today accepts only `REDMEN_OPS_DATA_SOURCE=fixture` (`src/redmen_ops/settings.py:44`). The Simpro UAT
reader exists only on `feat/scheduling-and-notice-timing`. So all three templates set `fixture` now, and
`.env.stage.example` and `.env.main.example` carry a comment: switch to `simpro_uat` once the UAT reader has reached
this branch. Should anyone switch too early, the container refuses to start, and `deploy.ps1` prints the reason from
the container log and puts the previous image back (or, on a first deploy with nothing to go back to, stops and says so).

Stage and main use the same personal Simpro UAT key for now. The runbook repeats the existing warning: ask for a key
limited to Simpro UAT before anything runs outside this PC.

### The single image setting

`deploy/image.env` (in git) holds one line: `REDMEN_OPS_IMAGE=ghcr.io/liam-moriarty/redmen-ops`. The workflows and
`deploy.ps1` both read it. Moving to Google Artifact Registry changes this line and the workflow's registry sign-in step,
nothing else.

### Image tags

| Tag | Set when | Moves? |
|---|---|---|
| `sha-<12-char commit>` | every build on `dev` | never |
| `tree-<git tree hash>` | every build on `dev` | never; used to find the build for promotion |
| `dev` | build on `dev` | yes |
| `stage` | promotion on `stage` | yes |
| `v0.x.y` | release on `main` | never |
| `latest` | release on `main` | yes |

Each image carries OCI labels for the source repository, the commit and the version.

### Workflows (`.github/workflows/`)

**`ci.yml`: checks (replaces today's file).**
- Runs on: every pull request; pushes to `dev`, `stage`, `main`; can be called by the other workflows.
- Jobs, each a separate required check:
  1. `lint`: ruff check, ruff format check.
  2. `types`: mypy.
  3. `tests`: pytest (the live tests stay skipped by `-m 'not live'`).
  4. `kit-check`: the Hub kit's own check, which must print `READY TO DEPLOY` (the command from `docs/runbook.md`).
  5. `audit`: pip-audit with the two named exceptions and their comment.
  6. `secrets`: gitleaks on the full history.
  7. `image-scan`: build the production image (not the tests image) and scan it with Trivy; fail on HIGH or CRITICAL
     findings that have a fix available. Exceptions, if ever needed, go in a `.trivyignore` file with a reason
     on each line, like the pip-audit ones.
  8. `branch-flow` (pull requests only): a PR into `stage` must come from `dev`; a PR into `main` must come from
     `stage`. A PR into `dev` may come from any branch.
- Checks still run inside the `tests` compose service, as now, so local and CI runs match.
- A newer push to the same pull request cancels the older run.

**`publish-dev.yml`: build on `dev`.**
- Runs on push to `dev`, after `ci.yml` passes on that commit.
- Builds the production image once (Docker Buildx, layer cache in GitHub Actions cache), pushes it with `sha-…`,
  `tree-…` and `dev`.

**`promote-stage.yml`: promote to `stage`.**
- Runs on push to `stage`, after `ci.yml` passes.
- Looks up the image tagged `tree-<tree hash of this commit>`. If found, adds the tag `stage` to that same image (no
  rebuild; a registry-side retag). If not found, it fails and says that `stage` must match a commit already built on
  `dev`.

**`release.yml`: release on `main`.**
- Runs on push to `main`, after `ci.yml` passes.
- Reads the version from `pyproject.toml`. Fails if the git tag `v<version>` already exists ("raise the version in
  pyproject.toml and CHANGELOG.md").
- Fails if `CHANGELOG.md` has no `## [<version>]` section.
- Finds the image by tree hash, as for stage, and tags it `v<version>` and `latest`.
- Creates the git tag `v<version>` and a GitHub release whose text is that CHANGELOG section.

**`cleanup.yml`: tidy the registry.**
- Weekly. Deletes untagged images and `sha-`/`tree-` images older than 60 days, unless that image also carries a
  `v…`, `dev`, `stage` or `latest` tag. Release images are never deleted.

**All workflows:** minimal `permissions` per job (`contents: read` by default; `packages: write` only for publishing;
`contents: write` only for the release job). Third-party actions pinned to a full commit SHA with the version in a
comment. Signing in to GHCR uses the built-in `GITHUB_TOKEN`; no extra secrets are stored in GitHub.

**`.github/dependabot.yml`:** weekly updates for GitHub Actions and the Docker base image. Python packages are left out,
because `google-adk` and its dependencies are pinned by the Hub kit.

### Deploying on the PC

**`deploy/compose.yml`**: one compose file for all three environments. It uses `image:` (no `build:`) and takes the
environment from variables: image tag, host port, settings file, public URL. The project name keeps the volumes apart.

**`scripts/deploy.ps1 <dev|stage|main> [-Version <tag>]`** (PowerShell 5.1 compatible):
1. Checks that `.env.<env>` exists and that `docker login ghcr.io` has been done; if not, says exactly what to do.
2. Works out the tag: `dev`, `stage`, or for `main` the newest `v…` release (or the one given with `-Version`, which
   also works for dev and stage with any `sha-…` tag).
3. Records the image currently running in that environment.
4. Pulls the new image, starts it with `docker compose -p redmen-ops-<env> -f deploy/compose.yml up -d`.
5. Waits up to 2 minutes for the container to be healthy. If it is not: prints the last log lines, starts the
   recorded previous image again, and exits with an error.
6. Prints what is running now (tag, commit, port) and reminds that the Hub needs **Check for changes**, then
   **Apply** if crews changed.

**`scripts/deploy.ps1 <env> -Status`** shows what each environment is running. **`-Down`** stops one environment and
keeps its data.

**First move of today's setup to `main`:** today's container is project `redmen-ops` with volume `redmen-ops_ledger`.
The runbook gives the steps to stop it and, optionally, copy its ledger into `redmen-ops-main_ledger`, so the existing
Hub agent on port 8030 continues with its history. The old container is stopped only after the first `main` release
exists, and `deploy.ps1` on a first deploy with nothing to roll back to tells Fernando to restart the old one
(`docker compose up -d redmen-ops`) if the new one fails. Nothing is deleted automatically.

The existing `docker-compose.yml` (local build, `adk` screen, `tests`) is unchanged. The local `adk` screen keeps port
8031.

### What Fernando does by hand (written as steps in the runbook)

1. Nothing in GitHub's branch settings for now (see "Free plan" below). Before merging any pull request, check that
   every `ci` check is green. In Settings → General, keep "Allow merge commits" on, because promotions use it.
2. Create a GitHub personal access token with `read:packages` only and run `docker login ghcr.io` once on the PC.
3. Register two new agents in the Hub (dev, stage) and put each key in its `.env` file.
4. Copy `.env.*.example` to `.env.dev`, `.env.stage`, `.env.main` and fill them in.

### Free plan: what GitHub enforces and what the pipeline enforces

On a free personal account, GitHub's branch protection and rulesets do not apply to private repositories. So GitHub
cannot stop a merge when a check is red, cannot block direct pushes to `dev`, `stage` or `main`, and cannot restrict the
merge method per branch. The pipeline makes up for it where it matters most:

- `publish-dev.yml`, `promote-stage.yml` and `release.yml` publish nothing unless every `ci.yml` check passed on that
  exact commit. A red merge can land, but it can never become an image, a promotion or a release.
- `branch-flow` shows a red check on a PR into `stage` not from `dev`, or into `main` not from `stage`.
- The promote and release lookups fail with a clear message if the merge was not a merge commit of a tested `dev` build.
- The workflows set their own token rights in `permissions:` (the release job needs `contents: write` to create the tag
  and release; `packages: write` to tag images), which works on a personal account without extra settings.
- The image goes to the GHCR package of the same account, so Fernando's `read:packages` token can pull it.

When the repository moves to an organisation, or to a paid plan, the runbook lists the branch rules to switch on
(require a pull request, require the `ci` checks by name, merge commits only on `stage` and `main`, no force-push, no
deletion). Nothing in the pipeline changes.

### Moving to Google Artifact Registry (Phase 2)

A runbook section lists what the Google Cloud project admin creates (an Artifact Registry Docker repository in
`australia-southeast2`, a Workload Identity Federation trust for this GitHub repository, a service account allowed to
push) and the two edits on our side: the line in `deploy/image.env`, and the registry sign-in step in the workflows
(`google-github-actions/auth` instead of the `GITHUB_TOKEN` sign-in). Deploying to Agent Runtime is a later, separate
design.

### Documents to update

- `docs/runbook.md`: the deploy, rollback, status, first move and by-hand steps above, plus the Artifact Registry move.
- `README.md`: a short "How changes ship" section.
- `CLAUDE.md`: branch names `dev`, `stage`, `main` (replacing "main, staging, prod"), and the environments table.
- `CHANGELOG.md`: an `[Unreleased]` entry for the pipeline.

## Calls made after the builder check (Claude's, for Fernando to check)

1. **The version is raised on `dev`, not in the PR to `main`.** A release starts as a small PR into `dev` that raises
   `pyproject.toml` and adds the `CHANGELOG.md` section; it is then promoted to `stage` and `main` like any change.
   Otherwise the commit on `main` would have no image built on `dev`. The version is also baked into the image
   (build argument → `REDMEN_OPS_VERSION`), so the Hub sees the released number instead of the default `0.1.0`
   (`settings.py:61`).
2. **Promotion PRs (`dev` → `stage`, `stage` → `main`) use "Create a merge commit".** With that method and nothing
   committed directly on `stage` or `main`, the merged tree equals the `dev` tree, so the tree-hash lookup finds the
   image. The runbook says so (GitHub cannot enforce it on the free plan). If the lookup fails, the workflow says why
   and nothing is published.
3. **Trivy exceptions:** the builder may add the two `opentelemetry-api` advisories already accepted for pip-audit to
   `.trivyignore`, with the same comment. Any other finding on the first run is reported to Fernando, not ignored.

## Left to the builder

- Exact action versions, Trivy settings and Buildx cache keys.
- How the workflows wait for `ci.yml` (reusable workflow call, or `workflow_run`), as long as no image is published from
  a commit whose checks failed.
- The registry retag tool (`docker buildx imagetools create`, `crane` or `oras`).
- Wording of the script's messages (plain English for staff; no developer wording in anything a user sees).
- How to test the workflows before merge (for example `actionlint` in CI and a dry run of `deploy.ps1` against a local
  image).
