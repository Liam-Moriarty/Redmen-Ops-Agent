variable "project_id" {
  description = "GCP project that holds the repository."
  type        = string
}

variable "region" {
  description = "Region of the repository."
  type        = string
}

variable "repository_id" {
  description = "Name of the Docker repository."
  type        = string
}

variable "keep_recent_versions" {
  description = "How many recent images to keep; older untagged images are cleaned up."
  type        = number
  default     = 20
}

variable "labels" {
  description = "Labels added to the repository."
  type        = map(string)
  default     = {}
}
