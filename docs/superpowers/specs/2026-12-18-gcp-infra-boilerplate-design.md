# GCP infrastructure boilerplate (Terraform) - design

Date: 18 Dec 2026. Approved by Fernando on 18 Dec 2026 (chat). Short design.

## Why
Redmen Ops runs today only on the PC (Docker, `scripts/deploy.ps1`, ports 8050/8040/8030). The team will move it to
Google Cloud. The GCP project is not given yet (waiting for the lead), so this change prepares the Terraform code only,
ready to fill in and apply once the project exists.

## Goals
- An `infra/` folder in the repository root with Terraform modules and three environments: `dev`, `stage`, `main`.
- All three environments in **one GCP project**, region `australia-southeast1`.
- The app runs on **Cloud Run**.
- **GitHub deploys** (keyless sign-in through Workload Identity Federation).
- `terraform fmt` and `terraform validate` pass with no project.

## Non-goals
- Applying anything, creating the project, or the GitHub deploy workflow (comes once the project exists).
- Changing the app (the SQLite ledger, the clock, the Hub connection).
- Real Simpro, Simpro UAT or Redadair Forms in the cloud.

## Anti-goals
- No secret values in Terraform code, tfvars committed to git, or state outputs.
- No service-account key files.
- Nothing that sends email or writes to Simpro.

## Decisions (Fernando, 18 Dec)
1. Cloud Run is the platform.
2. Made-up records first: every cloud environment uses `REDMEN_OPS_DATA_SOURCE` made-up records, never Simpro UAT
   (its key is personal and stays on the PC).
3. One project for now, region `australia-southeast1`; boilerplate and folder structure only.
4. GitHub deploys.

## Approaches
- **One project, resources named per environment (chosen).** Shared Artifact Registry and state bucket; one Cloud Run
  service, service account and set of secrets per environment; state under a prefix per environment. Cheapest and
  fits "one project now". Isolation is by naming and IAM only. Every module takes `project_id`, so moving to a project
  per environment later is a tfvars change.
- One project per environment: stronger isolation, but no project exists and the lead is giving one.
- Terraform workspaces instead of env folders: less code, but easy to apply to the wrong environment; folders make the
  environment explicit in the path and the backend.

## Layout
```
infra/
  README.md
  bootstrap/            run once by hand: enables the APIs, creates the state bucket
  modules/
    artifact_registry/  Docker repository (shared)
    service_account/    runtime service account + project roles
    secrets/            Secret Manager secrets (containers only; values added by hand) + accessor binding
    cloud_run_service/  the Redmen Ops service
    github_oidc/        Workload Identity pool/provider + deployer service account (shared)
  shared/               one root for the shared pieces (registry, GitHub sign-in)
  envs/dev|stage|main/  one root each: service account, secrets, Cloud Run service
```

## Cloud Run settings (our calls)
- One instance, never scaled to zero (`min = max = 1`), CPU always allocated: the 07:00 morning cards and the visit
  checks run on timers inside the app.
- The ledger lives on the container's own disk and is **lost on every restart** (like `docker compose down -v`).
  Accepted for made-up records only. Before real data: a real database (Cloud SQL), which is an app change.
- Public ingress, no Cloud Run IAM sign-in: the Hub calls the agent and the app checks the Hub's signature itself.
  Confirm when the Hub's location is known.
- Vertex AI through the runtime service account (no ADC file); `HUB_AGENT_KEY` from Secret Manager.
- Image from Artifact Registry (Cloud Run cannot pull from GHCR directly).

## Left to the builder
Provider versions, variable names, labels, the exact role lists.
