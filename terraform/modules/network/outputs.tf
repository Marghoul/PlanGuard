output "vpc_id" {
  description = "VPC id."
  value       = aws_vpc.this.id
}

output "private_subnet_ids" {
  description = "Private subnet ids."
  value       = aws_subnet.private[*].id
}

output "workload_security_group_id" {
  description = "Security group for in-VPC workloads."
  value       = aws_security_group.workload.id
}

output "gateway_endpoint_ids" {
  description = "S3 and DynamoDB gateway endpoint ids."
  value       = { s3 = aws_vpc_endpoint.s3.id, dynamodb = aws_vpc_endpoint.dynamodb.id }
}
