terraform {
  backend "gcs" {
    bucket = "REPLACE-with-the-state-bucket"
    prefix = "redmen-ops/shared"
  }
}
