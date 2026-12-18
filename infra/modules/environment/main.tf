locals {
  name = "redmen-ops-${var.environment}"
  labels = {
    app         = "redmen-ops"
    environment = var.environment
    managed_by  = "terraform"
  }

  # Cloud Run's address is known before the service exists: https://<name>-<project number>.<region>.run.app
  public_url = "https://${local.name}-${data.google_project.this.number}.${var.region}.run.app/a2a"

  hub_key_secret_id = "${local.name}-hub-agent-key"
}

data "google_project" "this" {
  project_id = var.project_id
}

module "runtime_account" {
  source = "../service_account"

  project_id   = var.project_id
  account_id   = "${local.name}-run"
  display_name = "Redmen Ops ${var.environment} (Cloud Run)"
  project_roles = [
    "roles/aiplatform.user",
    "roles/logging.logWriter",
    "roles/monitoring.metricWriter",
  ]
}

module "secrets" {
  source = "../secrets"

  project_id     = var.project_id
  region         = var.region
  secret_ids     = [local.hub_key_secret_id]
  accessor_email = module.runtime_account.email
  labels         = local.labels
}

module "service" {
  source = "../cloud_run_service"

  project_id            = var.project_id
  region                = var.region
  name                  = local.name
  image                 = var.image
  service_account_email = module.runtime_account.email
  deletion_protection   = var.deletion_protection
  labels                = local.labels

  env = merge({
    REDMEN_OPS_ENVIRONMENT    = var.environment
    REDMEN_OPS_DATA_SOURCE    = var.data_source
    REDMEN_OPS_HOST           = "0.0.0.0"
    REDMEN_OPS_PORT           = "8030"
    REDMEN_OPS_PUBLIC_URL     = local.public_url
    REDMEN_OPS_LEDGER_PATH    = "/data/ledger.sqlite3"
    REDMEN_OPS_GEMINI         = "vertex"
    REDMEN_OPS_MODEL          = var.model
    REDMEN_OPS_DEPARTMENT     = var.department
    REDMEN_OPS_LEADS          = var.leads
    GOOGLE_GENAI_USE_VERTEXAI = "true"
    GOOGLE_CLOUD_PROJECT      = var.project_id
    HUB_MODEL_LOCATION        = var.model_location
  }, var.extra_env)

  # The service may only start once its account can read the Hub key.
  depends_on = [module.secrets]

  secret_env = {
    HUB_AGENT_KEY = module.secrets.secret_ids[local.hub_key_secret_id]
  }
}

# GitHub's deployer may start new revisions that run as this environment's account.
resource "google_service_account_iam_member" "deployer_acts_as_runtime" {
  service_account_id = module.runtime_account.name
  role               = "roles/iam.serviceAccountUser"
  member             = "serviceAccount:${var.deployer_email}"
}
