output "secret_ids" {
  description = "Secret names by the name given."
  value       = { for k, s in google_secret_manager_secret.this : k => s.secret_id }
}
