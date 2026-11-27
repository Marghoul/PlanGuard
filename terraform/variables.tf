variable "project_name" {
  description = "Prefix for all resource names."
  type        = string
  default     = "planguard"

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{2,20}$", var.project_name))
    error_message = "project_name: 3-21 lowercase letters, digits or dashes."
  }
}

variable "environment" {
  description = "Deployment environment."
  type        = string

  validation {
    condition     = contains(["dev", "prod"], var.environment)
    error_message = "environment must be dev or prod."
  }
}

variable "aws_region" {
  description = "AWS region for all regional resources."
  type        = string
  default     = "eu-north-1"
}

variable "github_repository" {
  description = "Repository that hosts PlanGuard itself (owner/name). Used for tags and the CI OIDC role."
  type        = string
  default     = "Marghoul/PlanGuard"
}

variable "alert_email" {
  description = "E-mail for CloudWatch alarms and the AWS Budget alert. Empty disables subscriptions. Pass via TF_VAR_alert_email."
  type        = string
  default     = ""
}

variable "budget_limit_usd" {
  description = "Monthly AWS Budget limit; alert at 100% actual and forecasted."
  type        = number
  default     = 1
}

variable "gemini_model" {
  description = "Gemini model id used for explanations."
  type        = string
  default     = "gemini-flash-latest"
}

variable "github_app_id" {
  description = "Numeric App ID of the PlanGuard GitHub App (Settings -> Developer settings -> GitHub Apps). Empty until the App is created."
  type        = string
  default     = ""
}

variable "github_app_client_id" {
  description = "Client ID of the GitHub App (used for Sign in with GitHub)."
  type        = string
  default     = ""
}

variable "github_app_slug" {
  description = "URL slug of the GitHub App (github.com/apps/<slug>), used for install links."
  type        = string
  default     = ""
}

variable "oidc_audience" {
  description = "Audience the GitHub Action requests for its OIDC token."
  type        = string
  default     = "planguard"
}

variable "ai_daily_limit" {
  description = "Gemini explanations per App installation per day on the service key (organisations with their own key are not limited)."
  type        = number
  default     = 30
}

variable "manual_ai_daily_limit" {
  description = "Gemini explanations per user per day for manual uploads."
  type        = number
  default     = 10
}

variable "gemini_fallback_model" {
  description = "Lighter Gemini model tried when the main one is overloaded (HTTP 429/5xx). Empty disables the fallback."
  type        = string
  default     = "gemini-flash-lite-latest"
}

variable "report_language" {
  description = "Language of bot texts: PR comments, commit statuses, Gemini explanations, onboarding PRs (en or ru). The dashboard has its own EN/RU switch."
  type        = string
  default     = "en"

  validation {
    condition     = contains(["en", "ru"], var.report_language)
    error_message = "report_language must be en or ru."
  }
}

variable "block_threshold" {
  description = "Risk score (0-100) at which PlanGuard fails the commit status and blocks merge."
  type        = number
  default     = 40
}

variable "log_retention_days" {
  description = "CloudWatch Logs retention for Lambda and API logs."
  type        = number
  default     = 14
}

variable "plan_retention_days" {
  description = "How long redacted plan files stay in S3."
  type        = number
  default     = 30
}

variable "history_retention_days" {
  description = "TTL for analysis records in DynamoDB."
  type        = number
  default     = 180
}

variable "dynamodb_billing_mode" {
  description = "PROVISIONED (5 RCU/WCU, inside the always-free 25 RCU/WCU) or PAY_PER_REQUEST."
  type        = string
  default     = "PROVISIONED"
}

variable "enable_point_in_time_recovery" {
  description = "DynamoDB PITR for the history table (small extra cost)."
  type        = bool
  default     = false
}

variable "force_destroy_buckets" {
  description = "Allow terraform destroy to delete non-empty buckets (true for dev)."
  type        = bool
  default     = false
}

variable "vpc_cidr" {
  description = "CIDR of the PlanGuard VPC."
  type        = string
  default     = "10.20.0.0/16"
}

variable "api_throttle_rate" {
  description = "Steady-state requests per second for the HTTP API."
  type        = number
  default     = 5
}

variable "api_throttle_burst" {
  description = "Burst limit for the HTTP API."
  type        = number
  default     = 10
}

variable "extra_cors_origins" {
  description = "Additional origins allowed to call the API (e.g. http://localhost:8000 for local dashboard work)."
  type        = list(string)
  default     = []
}

variable "enable_github_oidc" {
  description = "Create a read-only IAM role that GitHub Actions can assume via OIDC to run terraform plan on this project."
  type        = bool
  default     = false
}

variable "create_github_oidc_provider" {
  description = "Create the account-wide GitHub OIDC provider (only one per account; set false in the second environment)."
  type        = bool
  default     = true
}
