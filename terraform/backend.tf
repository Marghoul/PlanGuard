# Remote state in S3 with native lock files (no DynamoDB lock table needed).
# Partial configuration: values come from environments/<env>.backend.hcl
# plus -backend-config="bucket=<state bucket>" (created by terraform/bootstrap).
#
#   terraform init -reconfigure \
#     -backend-config=environments/dev.backend.hcl \
#     -backend-config="bucket=planguard-tfstate-<ACCOUNT_ID>"
terraform {
  backend "s3" {}
}
