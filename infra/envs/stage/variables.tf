variable "project_id" {
  description = "The GCP project given by the lead (the same one for dev, stage and main for now)."
  type        = string
}

variable "region" {
  description = "Region of this environment."
  type        = string
  default     = "australia-southeast1"
}

variable "image" {
  description = "Image for the first deploy; GitHub deploys the later ones."
  type        = string
  # Google's sample container, so the service can be created before the first real image is pushed.
  default = "us-docker.pkg.dev/cloudrun/container/hello"
}

variable "deployer_email" {
  description = "deployer_email output of infra/shared."
  type        = string
}

variable "deletion_protection" {
  description = "Refuse terraform destroy of the service."
  type        = bool
  default     = true
}
