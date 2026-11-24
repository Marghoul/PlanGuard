environment = "dev"
aws_region  = "eu-north-1"

# Cheap and disposable.
force_destroy_buckets         = true
enable_point_in_time_recovery = false
log_retention_days            = 7
plan_retention_days           = 14
history_retention_days        = 90
budget_limit_usd              = 1

# Local dashboard development: python -m http.server 8000 in src/frontend
extra_cors_origins = ["http://localhost:8000"]

# Read-only role for the self-check workflow (creates the account-wide OIDC provider).
enable_github_oidc          = true
create_github_oidc_provider = true
