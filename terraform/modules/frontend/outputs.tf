output "domain_name" {
  description = "CloudFront domain of the dashboard."
  value       = aws_cloudfront_distribution.site.domain_name
}

output "distribution_id" {
  description = "CloudFront distribution id (for cache invalidation)."
  value       = aws_cloudfront_distribution.site.id
}

output "bucket_name" {
  description = "Site bucket name."
  value       = aws_s3_bucket.site.bucket
}
