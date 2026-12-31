output "api_alb_dns_name" {
  description = "HTTPS ALB DNS name for AarogyaVahan API."
  value       = aws_lb.api.dns_name
}

output "rds_endpoint" {
  description = "Private RDS PostgreSQL 16 Multi-AZ endpoint."
  value       = aws_db_instance.postgres.endpoint
}

output "redis_primary_endpoint" {
  description = "Private ElastiCache Redis 7 TLS endpoint."
  value       = aws_elasticache_replication_group.redis.primary_endpoint_address
}

output "landing_cloudfront_domain" {
  description = "CloudFront domain for apps/landing."
  value       = aws_cloudfront_distribution.landing.domain_name
}

output "kyc_bucket_name" {
  description = "Encrypted private S3 bucket for KYC documents."
  value       = aws_s3_bucket.kyc_docs.bucket
}
