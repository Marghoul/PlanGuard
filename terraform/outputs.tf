output "dashboard_url" {
  description = "Public HTTPS URL of the dashboard (CloudFront)."
  value       = "https://${module.frontend.domain_name}"
}

output "api_url" {
  description = "Base URL of the HTTP API. Put it into the PLANGUARD_API_URL repository variable."
  value       = module.api.api_url
}

output "analyze_endpoint" {
  description = "Endpoint the GitHub Action posts signed plans to."
  value       = "${module.api.api_url}/analyze"
}

output "ssm_parameters" {
  description = "SSM parameters to fill with real secrets (aws ssm put-parameter --overwrite)."
  value       = module.secrets.parameter_names
}

output "hmac_secret" {
  description = "Shared HMAC secret for the GitHub Action (repository secret PLANGUARD_HMAC_SECRET)."
  value       = module.secrets.hmac_secret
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
