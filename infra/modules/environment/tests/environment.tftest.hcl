# Offline checks (no project, no credentials): terraform init && terraform test
mock_provider "google" {
  mock_data "google_project" {
    defaults = {
      number = "123456789012"
    }
  }
  mock_resource "google_service_account" {
    defaults = {
      email = "redmen-ops-dev-run@example-project.iam.gserviceaccount.com"
      name  = "projects/example-project/serviceAccounts/redmen-ops-dev-run@example-project.iam.gserviceaccount.com"
    }
  }
}

variables {
  project_id     = "example-project"
  environment    = "dev"
  image          = "us-docker.pkg.dev/cloudrun/container/hello"
  deployer_email = "redmen-ops-deployer@example-project.iam.gserviceaccount.com"
}

run "dev_uses_made_up_records_one_instance_and_the_secret_key" {
  command = plan

  assert {
    condition     = module.service.name == "redmen-ops-dev"
    error_message = "The service must be named redmen-ops-<env>."
  }

  assert {
    condition     = local.public_url == "https://redmen-ops-dev-123456789012.australia-southeast1.run.app/a2a"
    error_message = "The Hub address must follow Cloud Run's URL in australia-southeast1."
  }

  assert {
    condition     = local.hub_key_secret_id == "redmen-ops-dev-hub-agent-key"
    error_message = "Each environment needs its own Hub key secret."
  }
}

run "an_unknown_environment_is_refused" {
  command = plan

  variables {
    environment = "prod"
  }

  expect_failures = [var.environment]
}

run "simpro_uat_is_refused_in_the_cloud" {
  command = plan

  variables {
    data_source = "simpro_uat"
  }

  expect_failures = [var.data_source]
}
