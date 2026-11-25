output "dashboard_url" {
  description = "Public HTTPS URL of the dashboard (CloudFront)."
  value       = "https://${module.frontend.domain_name}"
}

output "api_url" {
  description = "Base URL of the HTTP API. Put it into the PLANGUARD_API_URL repository variable."
  value       = module.api.api_url
}

output "analyze_endpoint" {
  description = "Endpoint the GitHub Action posts plans to (authenticated with a GitHub OIDC token)."
  value       = "${module.api.api_url}/analyze"
}

output "github_app_settings" {
  description = "Values to enter when registering the PlanGuard GitHub App."
  value = {
    homepage_url = "https://${module.frontend.domain_name}"
    callback_url = "${module.api.api_url}/auth/callback"
    webhook_url  = "${module.api.api_url}/github/webhook"
    install_url  = var.github_app_slug == "" ? "(set github_app_slug)" : "https://github.com/apps/${var.github_app_slug}/installations/new"
  }
}

output "ssm_parameters" {
  description = "SSM parameters to fill with real secrets (aws ssm put-parameter --overwrite)."
  value       = module.secrets.parameter_names
}

output "webhook_secret" {
  description = "Webhook secret for the GitHub App settings: terraform output -raw webhook_secret"
  value       = module.secrets.webhook_secret
  sensitive   = true
}

output "plans_bucket" {
  description = "S3 bucket with redacted plan files."
  value       = module.storage.plans_bucket_name
}

output "history_table" {
  description = "DynamoDB table with analysis history."
  value       = module.database.history_table_name
}

output "vpc_id" {
  description = "VPC created by the network module."
  value       = module.network.vpc_id
}

output "cloudwatch_dashboard" {
  description = "CloudWatch dashboard name."
  value       = module.monitoring.dashboard_name
}

output "alerts_topic_arn" {
  description = "SNS topic for alarms."
  value       = module.monitoring.alerts_topic_arn
}

output "github_plan_role_arn" {
  description = "IAM role for the self-check workflow (secret AWS_PLAN_ROLE_ARN). Empty when OIDC is disabled."
  value       = module.iam.github_plan_role_arn
}
