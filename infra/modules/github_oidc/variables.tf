variable "project_id" {
  description = "GCP project of the identity pool and the deployer."
  type        = string
}

variable "github_repository" {
  description = "The only GitHub repository allowed to sign in, as owner/name."
  type        = string

  validation {
    condition     = can(regex("^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$", var.github_repository))
    error_message = "github_repository must look like owner/name."
  }
}

variable "pool_id" {
  description = "Workload identity pool id."
  type        = string
  default     = "github"
}

variable "provider_id" {
  description = "Workload identity provider id."
  type        = string
  default     = "github-actions"
}

variable "deployer_account_id" {
  description = "Account id of the service account GitHub deploys as."
  type        = string
  default     = "redmen-ops-deployer"
}

variable "artifact_registry_location" {
  description = "Region of the image repository the deployer pushes to."
  type        = string
}

variable "artifact_registry_repository" {
  description = "Image repository the deployer pushes to."
  type        = string
}
