variable "project_id" {
  description = "GCP project of this environment."
  type        = string
}

variable "region" {
  description = "Region of this environment."
  type        = string
  default     = "australia-southeast1"
}

variable "environment" {
  description = "dev, stage or main. Also names the Hub key the app uses."
  type        = string

  validation {
    condition     = contains(["dev", "stage", "main"], var.environment)
    error_message = "environment must be dev, stage or main."
  }
}

variable "image" {
  description = "Image for the first deploy. Later deploys come from GitHub."
  type        = string
}

variable "data_source" {
  description = "Where the app reads jobs from. The cloud uses made-up records only."
  type        = string
  default     = "fixture"

  validation {
    # Simpro UAT holds real client data and its key is personal: it stays on the PC.
    condition     = var.data_source == "fixture"
    error_message = "data_source must be fixture: Simpro UAT is not used in the cloud."
  }
}

variable "deployer_email" {
  description = "Service account GitHub deploys as (from the shared root)."
  type        = string
}

variable "model" {
  description = "Gemini model on Vertex AI."
  type        = string
  default     = "gemini-3.5-flash"
}

variable "model_location" {
  description = "Vertex AI location for the model."
  type        = string
  default     = "australia-southeast1"
}

variable "department" {
  description = "Hub department the agent belongs to."
  type        = string
  default     = "IT Systems"
}

variable "leads" {
  description = "Hub roles that lead the agent, comma separated."
  type        = string
  default     = "admin,test_users"
}

variable "extra_env" {
  description = "More plain environment variables, merged last."
  type        = map(string)
  default     = {}
}

variable "deletion_protection" {
  description = "Refuse terraform destroy of the service."
  type        = bool
  default     = true
}
