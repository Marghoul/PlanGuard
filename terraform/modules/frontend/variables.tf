variable "name_prefix" {
  description = "Prefix for resource names."
  type        = string
}

variable "account_id" {
  description = "AWS account id, appended to the bucket name."
  type        = string
}

variable "site_dir" {
  description = "Local directory with dashboard files."
  type        = string
}

variable "api_url" {
  description = "HTTP API base URL written into config.js."
  type        = string
}

variable "environment" {
  description = "Environment name shown in the dashboard."
  type        = string
}

variable "github_app_slug" {
  description = "GitHub App slug for the \"Install PlanGuard\" button (empty hides it)."
  type        = string
  default     = ""
}

variable "force_destroy" {
  description = "Allow deleting a non-empty bucket."
  type        = bool
  default     = false
}
