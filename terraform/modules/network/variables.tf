variable "name_prefix" {
  description = "Prefix for resource names."
  type        = string
}

variable "aws_region" {
  description = "Region used for VPC endpoint service names."
  type        = string
}

variable "cidr_block" {
  description = "VPC CIDR."
  type        = string
}

variable "az_count" {
  description = "Number of private subnets / availability zones."
  type        = number
  default     = 2
}
