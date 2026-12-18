variable "project_id" {
  description = "The GCP project given by the lead."
  type        = string
}

variable "region" {
  description = "Region of the state bucket."
  type        = string
  default     = "australia-southeast1"
}

variable "state_bucket_name" {
  description = "Globally unique name of the Terraform state bucket."
  type        = string
}
