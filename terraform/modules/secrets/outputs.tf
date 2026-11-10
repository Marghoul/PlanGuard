output "parameter_arns" {
  description = "ARNs of all PlanGuard SSM parameters."
  value       = concat([for p in aws_ssm_parameter.external : p.arn], [aws_ssm_parameter.hmac_secret.arn])
}

output "parameter_names" {
  description = "Names of all PlanGuard SSM parameters."
  value       = concat([for p in aws_ssm_parameter.external : p.name], [aws_ssm_parameter.hmac_secret.name])
}

output "hmac_secret" {
  description = "Generated HMAC secret."
  value       = random_password.hmac.result
  sensitive   = true
}
