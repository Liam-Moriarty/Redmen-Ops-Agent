output "state_bucket" {
  description = "Put this name in every backend.tf (bucket = ...)."
  value       = google_storage_bucket.state.name
}
