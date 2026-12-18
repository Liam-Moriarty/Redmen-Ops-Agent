output "repository_id" {
  description = "The repository's name."
  value       = google_artifact_registry_repository.this.repository_id
}

output "repository_url" {
  description = "Prefix for image names, for example <url>/redmen-ops:<tag>."
  value       = "${var.region}-docker.pkg.dev/${var.project_id}/${google_artifact_registry_repository.this.repository_id}"
}
