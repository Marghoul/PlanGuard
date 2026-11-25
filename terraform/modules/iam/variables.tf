variable "name_prefix" {
  description = "Prefix for resource names."
  type        = string
}

variable "aws_region" {
  description = "Region of the Lambda functions."
  type        = string
}

variable "account_id" {
  description = "AWS account id."
  type        = string
}

variable "function_names" {
  description = "Lambda function names keyed by role (analyzer, history)."
  type        = map(string)
}

variable "history_table_arn" {
  description = "ARN of the history table."
  type        = string
}

variable "pricing_table_arn" {
  description = "ARN of the pricing table."
  type        = string
}

variable "plans_bucket_arn" {
  description = "ARN of the plans bucket."
  type        = string
}

variable "ssm_parameter_arns" {
  description = "SSM parameter ARNs keyed by secret name (gemini_api_key, github_app_private_key, ...)."
  type        = map(string)
}

variable "ssm_prefix" {
  description = "SSM path prefix, e.g. /planguard/dev (organisation keys live under <prefix>/byok/)."
  type        = string
}

variable "enable_github_oidc" {
  description = "Create the GitHub Actions read-only plan role."
  type        = bool
  default     = false
}

variable "create_github_oidc_provider" {
  description = "Create the OIDC provider (false = reuse the existing one in the account)."
  type        = bool
  default     = true
}

variable "github_repository" {
  description = "owner/name allowed to assume the plan role."
  type        = string
}
