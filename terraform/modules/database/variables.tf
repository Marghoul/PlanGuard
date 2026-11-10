variable "name_prefix" {
  description = "Prefix for resource names."
  type        = string
}

variable "billing_mode" {
  description = "PROVISIONED or PAY_PER_REQUEST."
  type        = string
  default     = "PROVISIONED"

  validation {
    condition     = contains(["PROVISIONED", "PAY_PER_REQUEST"], var.billing_mode)
    error_message = "billing_mode must be PROVISIONED or PAY_PER_REQUEST."
  }
}

variable "read_capacity" {
  description = "RCU for the history table (PROVISIONED only)."
  type        = number
  default     = 5
}

variable "write_capacity" {
  description = "WCU for the history table (PROVISIONED only)."
  type        = number
  default     = 5
}

variable "enable_point_in_time_recovery" {
  description = "Enable PITR on both tables."
  type        = bool
  default     = false
}

variable "pricing" {
  description = "Price table: map(resource type => map(variant => monthly USD))."
  type        = map(map(number))
}
