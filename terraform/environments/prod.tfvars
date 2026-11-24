environment = "prod"
aws_region  = "eu-north-1"

# Keep data, longer retention, stricter blocking.
force_destroy_buckets         = false
enable_point_in_time_recovery = true
log_retention_days            = 30
plan_retention_days           = 30
history_retention_days        = 365
budget_limit_usd              = 1
block_threshold               = 40

extra_cors_origins = []

# The OIDC provider already exists (created by dev); prod does not need a CI role.
enable_github_oidc          = false
create_github_oidc_provider = false
