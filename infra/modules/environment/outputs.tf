output "service_name" {
  description = "Cloud Run service name."
  value       = module.service.name
}

output "service_url" {
  description = "The service's URL."
  value       = module.service.uri
}

output "a2a_url" {
  description = "Address to give the Hub when connecting the agent."
  value       = local.public_url
}

output "runtime_service_account" {
  description = "Service account the container runs as."
  value       = module.runtime_account.email
}

output "hub_key_secret" {
  description = "Secret to put the Hub key in (gcloud secrets versions add)."
  value       = local.hub_key_secret_id
}
