variable "project_id" {
  description = "GCP project of the service."
  type        = string
}

variable "region" {
  description = "Region of the service."
  type        = string
}

variable "name" {
  description = "Service name."
  type        = string
}

variable "image" {
  description = "Image to start with. Later deploys from GitHub change it; Terraform then leaves it alone."
  type        = string
}

variable "service_account_email" {
  description = "Service account the container runs as."
  type        = string
}

variable "container_port" {
  description = "Port the app listens on."
  type        = number
  default     = 8030
}

variable "cpu" {
  description = "CPU per instance."
  type        = string
  default     = "1"
}

variable "memory" {
  description = "Memory per instance. The ledger lives on the in-memory disk, so it counts here."
  type        = string
  default     = "1Gi"
}

variable "min_instances" {
  description = "Instances kept running. 1: the morning cards and visit checks run on timers inside the app."
  type        = number
  default     = 1
}

variable "max_instances" {
  description = "Most instances. 1: the ledger is a file inside one container and cannot be shared."
  type        = number
  default     = 1
}

variable "env" {
  description = "Plain environment variables."
  type        = map(string)
  default     = {}
}

variable "secret_env" {
  description = "Environment variables read from Secret Manager: variable name => secret name (latest version)."
  type        = map(string)
  default     = {}
}

variable "allow_public_access" {
  description = "Let anyone reach the service URL (the app itself checks the Hub's signature)."
  type        = bool
  default     = true
}

variable "deletion_protection" {
  description = "Refuse terraform destroy of the service."
  type        = bool
  default     = true
}

variable "labels" {
  description = "Labels added to the service."
  type        = map(string)
  default     = {}
}
