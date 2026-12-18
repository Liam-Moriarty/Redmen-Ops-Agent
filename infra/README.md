# Redmen Ops on Google Cloud (Terraform)

Boilerplate only: **nothing here has been applied.** It waits for the GCP project from the lead.
Design: `docs/superpowers/specs/2026-12-18-gcp-infra-boilerplate-design.md`.

## What it builds
All three environments live in **one GCP project** for now, in `australia-southeast1`.

| | Built by | What |
|---|---|---|
| Google APIs, state bucket | `bootstrap/` (once, by hand) | Turns on the APIs; a versioned, private bucket for Terraform state |
| Image repository, GitHub sign-in | `shared/` | Artifact Registry `redmen-ops`; GitHub Actions signs in with no key (only `Liam-Moriarty/Redmen-Ops-Agent`), as `redmen-ops-deployer` |
| dev / stage / main | `envs/<env>/` | Cloud Run service `redmen-ops-<env>`, its own service account (Vertex AI, logs, metrics), its own Hub key secret |

```
infra/
  bootstrap/   shared/   envs/{dev,stage,main}/
  modules/{artifact_registry,service_account,secrets,cloud_run_service,github_oidc,environment}/
```
Each environment's state is kept apart in the bucket (`redmen-ops/<env>`). Every root takes `project_id`, so moving
to a project per environment later only changes the tfvars.

## How each service runs
- **Made-up records only.** `data_source` must be `fixture`; Simpro UAT is refused in the cloud (its key is personal).
- **One instance, always on** (`min = max = 1`, CPU always allocated): the 07:00 morning cards and the visit checks
  run on timers inside the app.
- **The ledger is lost on every restart or new deploy**, like `docker compose down -v`. Fine for made-up records;
  real data needs a real database (Cloud SQL) first, which is an app change.
- **Public URL**; the app checks the Hub's signature itself. The Hub address is the `a2a_url` output. If the
  organisation blocks `allUsers`, set `allow_public_access = false` in the module and decide how the Hub calls in.
- Nothing is emailed and nothing is written to Simpro (unchanged from the app).

## When the project arrives
Needs: Terraform >= 1.6, `gcloud auth application-default login` as a project owner.

1. **Bootstrap**: `cd infra/bootstrap`, copy `terraform.tfvars.example` to `terraform.tfvars`, fill it in,
   `terraform init && terraform apply`. Keep its local state safe.
2. **Put the bucket name** (`state_bucket` output) into `shared/backend.tf` and the three `envs/*/backend.tf`.
3. **Shared**: `cd infra/shared`, fill `terraform.tfvars`, `terraform init && terraform apply`. Note the outputs.
4. **Hub keys first** (the service will not start without one): for each environment
   `printf '%s' "<key>" | gcloud secrets versions add redmen-ops-<env>-hub-agent-key --data-file=-`.
   The secret exists only after step 5's first apply, so run step 5 once, add the key, then apply again; or create
   the secret by hand first. (The key is the one the Hub shows on Connect for that agent: dev `redmen-ops-devs`, stage `redmen-ops-stage`, main `redmen-ops-main`; see `docs/runbook.md`.)
5. **Each environment**: `cd infra/envs/<env>`, fill `terraform.tfvars` (`deployer_email` from step 3),
   `terraform init && terraform apply`. It starts on Google's sample image; GitHub deploys the real one.
6. **GitHub**: add repository variables `GCP_WORKLOAD_IDENTITY_PROVIDER` and `GCP_DEPLOYER_SERVICE_ACCOUNT` from
   step 3's outputs. The deploy workflow is not written yet.

## Checks (no project needed)
```
terraform fmt -recursive -check infra
cd infra/<root> && terraform init -backend=false && terraform validate
cd infra/modules/environment && terraform init -backend=false && terraform test
cd infra/modules/cloud_run_service && terraform init -backend=false && terraform test
```

## Not done yet
- The GitHub workflow that pushes the image to Artifact Registry and deploys each environment.
- A database that survives restarts (Cloud SQL), before any real data.
- Whether the Hub can reach a public Cloud Run URL, and where the Hub itself runs.
- Budgets and alerts.
