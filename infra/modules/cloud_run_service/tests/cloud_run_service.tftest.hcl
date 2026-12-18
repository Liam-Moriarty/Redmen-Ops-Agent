# Offline checks (no project, no credentials): terraform init && terraform test
mock_provider "google" {}

variables {
  project_id            = "example-project"
  region                = "australia-southeast1"
  name                  = "redmen-ops-dev"
  image                 = "us-docker.pkg.dev/cloudrun/container/hello"
  service_account_email = "redmen-ops-dev-run@example-project.iam.gserviceaccount.com"
  env                   = { REDMEN_OPS_ENVIRONMENT = "dev" }
  secret_env            = { HUB_AGENT_KEY = "redmen-ops-dev-hub-agent-key" }
}

run "one_always_on_instance_and_the_key_from_secret_manager" {
  command = plan

  assert {
    condition     = google_cloud_run_v2_service.this.template[0].scaling[0].min_instance_count == 1 && google_cloud_run_v2_service.this.template[0].scaling[0].max_instance_count == 1
    error_message = "Exactly one instance: the ledger lives inside it and the timers must keep running."
  }

  assert {
    condition     = google_cloud_run_v2_service.this.template[0].containers[0].resources[0].cpu_idle == false
    error_message = "CPU must stay on between requests for the app's timers."
  }

  assert {
    condition = anytrue([
      for e in google_cloud_run_v2_service.this.template[0].containers[0].env :
      e.name == "HUB_AGENT_KEY" && try(e.value_source[0].secret_key_ref[0].secret, "") == "redmen-ops-dev-hub-agent-key" && e.value == null
    ])
    error_message = "HUB_AGENT_KEY must come from Secret Manager, never as a plain value."
  }

  assert {
    condition     = google_cloud_run_v2_service.this.location == "australia-southeast1"
    error_message = "The service must run in australia-southeast1."
  }
}

run "public_access_can_be_turned_off" {
  command = plan

  variables {
    allow_public_access = false
  }

  assert {
    condition     = length(google_cloud_run_v2_service_iam_member.public) == 0
    error_message = "No public invoker when allow_public_access is false."
  }
}
