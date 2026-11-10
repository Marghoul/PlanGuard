variable "name_prefix" {
  description = "Prefix for resource names."
  type        = string
}

variable "aws_region" {
  description = "Region for dashboard widgets."
  type        = string
}

variable "environment" {
  description = "Environment dimension of custom metrics."
  type        = string
}

variable "alert_email" {
  description = "E-mail for alarms and budget notifications; empty disables them."
  type        = string
  default     = ""
}

variable "budget_limit_usd" {
  description = "Monthly budget in USD."
  type        = number
  default     = 1
}

variable "function_names" {
  description = "Lambda function names keyed by role."
  type        = map(string)
}

variable "api_id" {
  description = "HTTP API id."
  type        = string
}
