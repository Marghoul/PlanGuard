output "plans_bucket_name" {
  description = "Plans bucket name."
  value       = aws_s3_bucket.plans.bucket
}

output "plans_bucket_arn" {
  description = "Plans bucket ARN."
  value       = aws_s3_bucket.plans.arn
}
