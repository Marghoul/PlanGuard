data "aws_caller_identity" "current" {}

locals {
  name_prefix = "${var.project_name}-${var.environment}"
  account_id  = data.aws_caller_identity.current.account_id
  ssm_prefix  = "/${var.project_name}/${var.environment}"

  function_names = {
    analyzer = "${local.name_prefix}-analyzer"
    history  = "${local.name_prefix}-history"
    account  = "${local.name_prefix}-account"
  }

  backend_source_dir = "${path.root}/../src/backend"
  frontend_dir       = "${path.root}/../src/frontend"
  pricing_file       = "${path.root}/../src/backend/planguard/pricing.json"
}

# Networking (VPC, private subnets, SGs, free gateway endpoints).
# Lambdas run outside the VPC on purpose: they only call public APIs
# (Gemini, GitHub) and AWS services, so a NAT Gateway (~$33/month) would be
# the only way out of the VPC. See docs/architecture.md, "Why Lambda is not in the VPC".
module "network" {
  source = "./modules/network"

  name_prefix = local.name_prefix
  aws_region  = var.aws_region
  cidr_block  = var.vpc_cidr
}

module "storage" {
  source = "./modules/storage"

  name_prefix         = local.name_prefix
  account_id          = local.account_id
  plan_retention_days = var.plan_retention_days
  force_destroy       = var.force_destroy_buckets
}

module "database" {
  source = "./modules/database"

  name_prefix                   = local.name_prefix
  billing_mode                  = var.dynamodb_billing_mode
  enable_point_in_time_recovery = var.enable_point_in_time_recovery
  pricing                       = jsondecode(file(local.pricing_file))
}

module "secrets" {
  source = "./modules/secrets"

  ssm_prefix = local.ssm_prefix
}

module "iam" {
  source = "./modules/iam"

  name_prefix                 = local.name_prefix
  aws_region                  = var.aws_region
  account_id                  = local.account_id
  function_names              = local.function_names
  history_table_arn           = module.database.history_table_arn
  pricing_table_arn           = module.database.pricing_table_arn
  plans_bucket_arn            = module.storage.plans_bucket_arn
  ssm_parameter_arns          = module.secrets.parameter_arns
  ssm_prefix                  = local.ssm_prefix
  enable_github_oidc          = var.enable_github_oidc
  create_github_oidc_provider = var.create_github_oidc_provider
  github_repository           = var.github_repository
}

module "frontend" {
  source = "./modules/frontend"

  name_prefix     = local.name_prefix
  account_id      = local.account_id
  site_dir        = local.frontend_dir
  api_url         = module.api.api_url
  environment     = var.environment
  github_app_slug = var.github_app_slug
  force_destroy   = var.force_destroy_buckets
}

module "api" {
  source = "./modules/api"

  name_prefix        = local.name_prefix
  function_names     = local.function_names
  source_dir         = local.backend_source_dir
  analyzer_role_arn  = module.iam.analyzer_role_arn
  history_role_arn   = module.iam.history_role_arn
  account_role_arn   = module.iam.account_role_arn
  log_retention_days = var.log_retention_days
  throttle_rate      = var.api_throttle_rate
  throttle_burst     = var.api_throttle_burst
  cors_origins       = concat(["https://${module.frontend.domain_name}"], var.extra_cors_origins)

  environment_variables = {
    ENVIRONMENT           = var.environment
    TABLE_NAME            = module.database.history_table_name
    PRICING_TABLE         = module.database.pricing_table_name
    PLANS_BUCKET          = module.storage.plans_bucket_name
    SSM_PREFIX            = local.ssm_prefix
    DASHBOARD_URL         = "https://${module.frontend.domain_name}"
    GEMINI_MODEL          = var.gemini_model
    GEMINI_FALLBACK_MODEL = var.gemini_fallback_model
    REPORT_LANGUAGE       = var.report_language
    BLOCK_THRESHOLD       = tostring(var.block_threshold)
    RETENTION_DAYS        = tostring(var.history_retention_days)

    # GitHub App (Sign in with GitHub, installation tokens) and Actions OIDC
    GITHUB_APP_ID    = var.github_app_id
    GITHUB_CLIENT_ID = var.github_app_client_id
    GITHUB_APP_SLUG  = var.github_app_slug
    OIDC_AUDIENCE    = var.oidc_audience

    # Gemini budget: calls per installation / per user (manual uploads) per day
    AI_DAILY_LIMIT        = tostring(var.ai_daily_limit)
    MANUAL_AI_DAILY_LIMIT = tostring(var.manual_ai_daily_limit)
  }
}

module "monitoring" {
  source = "./modules/monitoring"

  name_prefix      = local.name_prefix
  aws_region       = var.aws_region
  environment      = var.environment
  alert_email      = var.alert_email
  budget_limit_usd = var.budget_limit_usd
  function_names   = local.function_names
  api_id           = module.api.api_id
}
