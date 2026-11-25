output "analyzer_role_arn" {
  description = "Execution role of the analyzer Lambda."
  value       = aws_iam_role.analyzer.arn
}

output "history_role_arn" {
  description = "Execution role of the history Lambda."
  value       = aws_iam_role.history.arn
}

output "account_role_arn" {
  description = "Execution role of the account Lambda."
  value       = aws_iam_role.account.arn
}

output "github_plan_role_arn" {
  description = "Role for GitHub Actions OIDC (empty if disabled)."
  value       = var.enable_github_oidc ? aws_iam_role.github_plan[0].arn : ""
}
