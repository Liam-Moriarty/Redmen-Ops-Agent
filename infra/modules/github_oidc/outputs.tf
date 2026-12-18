output "workload_identity_provider" {
  description = "Value for google-github-actions/auth's workload_identity_provider."
  value       = google_iam_workload_identity_pool_provider.github.name
}

output "deployer_email" {
  description = "Value for google-github-actions/auth's service_account."
  value       = google_service_account.deployer.email
}
