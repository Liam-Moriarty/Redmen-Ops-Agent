# Pieces used by all three environments: the image repository and GitHub's sign-in.
provider "google" {
  project = var.project_id
  region  = var.region
}

module "registry" {
  source = "../modules/artifact_registry"

  project_id    = var.project_id
  region        = var.region
  repository_id = "redmen-ops"
  labels = {
    app        = "redmen-ops"
    managed_by = "terraform"
  }
}

module "github" {
  source = "../modules/github_oidc"

  project_id                   = var.project_id
  github_repository            = var.github_repository
  artifact_registry_location   = var.region
  artifact_registry_repository = module.registry.repository_id
}
