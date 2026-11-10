# Demo infrastructure for the PlanGuard live demo.
# It is never applied: CI only runs `terraform plan`, so mock credentials are
# enough and no AWS account is touched.
terraform {
  required_version = ">= 1.10.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
}

provider "aws" {
  region = "us-east-1"

  # Mock credentials: plan-only, nothing is ever created.
  access_key                  = "mock-access-key"
  secret_key                  = "mock-secret-key"
  skip_credentials_validation = true
  skip_requesting_account_id  = true
  skip_metadata_api_check     = true
  skip_region_validation      = true
}
