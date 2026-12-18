output "email" {
  description = "The service account's email."
  value       = google_service_account.this.email
}

output "name" {
  description = "The service account's full resource name."
  value       = google_service_account.this.name
}
