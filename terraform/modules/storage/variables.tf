variable "name_prefix" {
  description = "Prefix for resource names."
  type        = string
}

variable "account_id" {
  description = "AWS account id, appended to bucket names for global uniqueness."
  type        = string
}

variable "plan_retention_days" {
  description = "Days before plan files expire."
  type        = number
}

variable "force_destroy" {
  description = "Allow deleting a non-empty bucket."
  type        = bool
  default     = false
}
