variable "project_id" {
  description = "The GCP project given by the lead."
  type        = string
}

variable "region" {
  description = "Region of the shared pieces."
  type        = string
  default     = "australia-southeast1"
}

variable "github_repository" {
  description = "The only GitHub repository allowed to deploy."
  type        = string
  default     = "Liam-Moriarty/Redmen-Ops-Agent"
}
