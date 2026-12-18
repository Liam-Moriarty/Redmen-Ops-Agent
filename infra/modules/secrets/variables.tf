variable "project_id" {
  description = "GCP project of the secrets."
  type        = string
}

variable "region" {
  description = "The only region the secret values are stored in."
  type        = string
}

variable "secret_ids" {
  description = "Secret names to create. Only the empty secrets are made here; values are added by hand."
  type        = set(string)
}

variable "accessor_email" {
  description = "Service account allowed to read the secret values."
  type        = string
}

variable "labels" {
  description = "Labels added to every secret."
  type        = map(string)
  default     = {}
}
