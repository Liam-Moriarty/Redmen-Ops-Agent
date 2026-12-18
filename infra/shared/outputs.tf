output "registry_url" {
  description = "Image prefix; the image is <registry_url>/redmen-ops:<tag>."
  value       = module.registry.repository_url
}

output "workload_identity_provider" {
  description = "GitHub secret GCP_WORKLOAD_IDENTITY_PROVIDER."
  value       = module.github.workload_identity_provider
}

output "deployer_email" {
  description = "GitHub secret GCP_DEPLOYER_SERVICE_ACCOUNT, and deployer_email in each environment."
  value       = module.github.deployer_email
}
