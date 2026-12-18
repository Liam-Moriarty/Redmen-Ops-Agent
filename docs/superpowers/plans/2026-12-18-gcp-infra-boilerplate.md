# GCP infrastructure boilerplate Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Terraform modules and three environment roots (dev, stage, main) for Redmen Ops on Cloud Run in one GCP project.

**Architecture:** `infra/bootstrap` (APIs, state bucket) and `infra/shared` (Artifact Registry, GitHub keyless sign-in) are
applied once; `infra/envs/<env>` each create a runtime service account, Secret Manager secrets and the Cloud Run service,
reading the shared pieces by name. Every root takes `project_id`, so a project per environment later is a tfvars change.

**Tech Stack:** Terraform >= 1.6, hashicorp/google provider ~> 6.0, GCS backend.

**Spec:** `docs/superpowers/specs/2026-12-18-gcp-infra-boilerplate-design.md`

## Global Constraints
- Region `australia-southeast1`; one project for all three environments.
- Environments named exactly `dev`, `stage`, `main`; resources named `redmen-ops-<env>`.
- No secret values, no committed `*.tfvars`, no state, no key files in git (`.gitignore` in `infra/`).
- Cloud Run: `min_instance_count = max_instance_count = 1`, CPU always allocated, port 8030.
- Environment variables: `REDMEN_OPS_DATA_SOURCE` made-up records (never `simpro_uat`), `GOOGLE_GENAI_USE_VERTEXAI=true`,
  `HUB_AGENT_KEY` from Secret Manager.
- GitHub sign-in limited to the repository `Liam-Moriarty/Redmen-Ops-Agent`.

## Review Focus
1. A `terraform validate` in each root with no project and no credentials: must pass (`init -backend=false`).
2. A copied `terraform.tfvars.example` filled with a wrong environment name: a variable validation must refuse it.
3. A forgotten secret value: the service must point at the secret by name; Terraform never holds the value.
4. Anyone on GitHub other than this repository: the identity pool's condition must refuse them.
5. `simpro_uat` set as data source in a cloud tfvars: a validation must refuse it.

---

### Task 1: Modules
**Files:** `infra/modules/{artifact_registry,service_account,secrets,cloud_run_service,github_oidc}/{main,variables,outputs,versions}.tf`
- [ ] Write each module (inputs `project_id`, `region`, names; outputs ids/emails/urls).
- [ ] `terraform fmt -check -recursive infra` passes.

### Task 2: Bootstrap and shared roots
**Files:** `infra/bootstrap/*.tf`, `infra/shared/*.tf`, `terraform.tfvars.example`, `backend.tf` (shared prefix `shared`).
- [ ] `terraform init -backend=false && terraform validate` passes in both.

### Task 3: Environment roots
**Files:** `infra/envs/{dev,stage,main}/{main,variables,outputs,versions,backend}.tf`, `terraform.tfvars.example`.
- [ ] Variable validations for environment name and data source (Review Focus 2, 5).
- [ ] `terraform init -backend=false && terraform validate` passes in all three.

### Task 4: README, .gitignore, commit
- [ ] `infra/README.md`: order of first apply, what to fill in when the project arrives, what is not done.
- [ ] Commit.
