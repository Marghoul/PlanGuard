variable "name_prefix" {
  description = "Prefix for resource names."
  type        = string
}

variable "function_names" {
  description = "Lambda function names keyed by role (analyzer, history)."
  type        = map(string)
}

variable "source_dir" {
  description = "Directory with the Python backend package."
  type        = string
}

variable "analyzer_role_arn" {
  description = "Execution role for the analyzer."
  type        = string
}

variable "history_role_arn" {
  description = "Execution role for the history function."
  type        = string
}

variable "account_role_arn" {
  description = "Execution role for the account function."
  type        = string
}

variable "environment_variables" {
  description = "Environment variables for both functions."
  type        = map(string)
}

variable "log_retention_days" {
  description = "Retention of Lambda and access logs."
  type        = number
}

variable "throttle_rate" {
  description = "Steady-state request rate limit."
  type        = number
}

variable "throttle_burst" {
  description = "Burst limit."
  type        = number
}

variable "cors_origins" {
  description = "Origins allowed by CORS."
  type        = list(string)
}
