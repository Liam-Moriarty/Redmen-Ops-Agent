provider "google" {
  project = var.project_id
  region  = var.region
}

module "redmen_ops" {
  source = "../../modules/environment"

  project_id          = var.project_id
  region              = var.region
  environment         = "stage"
  image               = var.image
  deployer_email      = var.deployer_email
  deletion_protection = var.deletion_protection
}
