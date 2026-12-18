output "service_url" {
  description = "The service's URL."
  value       = module.redmen_ops.service_url
}

output "a2a_url" {
  description = "Address to give the Hub when connecting the agent."
  value       = module.redmen_ops.a2a_url
}

output "hub_key_secret" {
  description = "Secret to put the Hub key in before the first apply."
  value       = module.redmen_ops.hub_key_secret
}

output "runtime_service_account" {
  description = "Service account the container runs as."
  value       = module.redmen_ops.runtime_service_account
}
