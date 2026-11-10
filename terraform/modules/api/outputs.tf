output "api_url" {
  description = "Base URL of the HTTP API."
  value       = aws_apigatewayv2_api.this.api_endpoint
}

output "api_id" {
  description = "HTTP API id."
  value       = aws_apigatewayv2_api.this.id
}

output "function_names" {
  description = "Deployed Lambda function names."
  value       = { for k, f in aws_lambda_function.this : k => f.function_name }
}
