variable "project_id" {
  description = "GCP project of the service account."
  type        = string
}

variable "account_id" {
  description = "Service account id (6 to 30 characters)."
  type        = string
}

variable "display_name" {
  description = "Name shown in the console."
  type        = string
}

variable "project_roles" {
  description = "Project-level roles granted to the service account."
  type        = list(string)
  default     = []
}
