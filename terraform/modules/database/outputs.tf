output "history_table_name" {
  description = "History table name."
  value       = aws_dynamodb_table.history.name
}

output "history_table_arn" {
  description = "History table ARN."
  value       = aws_dynamodb_table.history.arn
}

output "pricing_table_name" {
  description = "Pricing table name."
  value       = aws_dynamodb_table.pricing.name
}

output "pricing_table_arn" {
  description = "Pricing table ARN."
  value       = aws_dynamodb_table.pricing.arn
}
