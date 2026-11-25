output "parameter_arns" {
  description = "ARN of every PlanGuard secret, keyed by short name."
  value = merge(
    { for k, p in aws_ssm_parameter.external : k => p.arn },
    { for k, p in aws_ssm_parameter.generated : k => p.arn },
  )
}

output "parameter_names" {
  description = "Names of all PlanGuard SSM parameters."
  value       = concat([for p in aws_ssm_parameter.external : p.name], [for p in aws_ssm_parameter.generated : p.name])
}

output "webhook_secret" {
  description = "Secret to paste into the GitHub App webhook settings."
  value       = random_password.generated["webhook_secret"].result
  sensitive   = true
}
