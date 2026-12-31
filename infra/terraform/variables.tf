variable "environment" {
  description = "Deployment environment (staging or production)."
  type        = string
  default     = "production"

  validation {
    condition     = contains(["staging", "production"], var.environment)
    error_message = "environment must be staging or production."
  }
}

variable "aws_region" {
  description = "Primary AWS region (DPDP India data residency)."
  type        = string
  default     = "ap-south-1"
}

variable "aws_dr_region" {
  description = "Disaster recovery AWS region inside India."
  type        = string
  default     = "ap-south-2"
}

variable "vpc_cidr" {
  description = "VPC CIDR block."
  type        = string
  default     = "10.42.0.0/16"
}

variable "api_image_uri" {
  description = "Immutable git-SHA container image URI for FastAPI + Celery."
  type        = string
}

variable "acm_certificate_arn" {
  description = "ACM TLS certificate ARN in ap-south-1 for API ALB."
  type        = string
}

variable "db_instance_class" {
  description = "RDS PostgreSQL 16 instance class right-sized for Tricity Pilot."
  type        = string
  default     = "db.t4g.medium"
}

variable "redis_node_type" {
  description = "ElastiCache Redis 7 node type."
  type        = string
  default     = "cache.t4g.small"
}

variable "api_desired_count" {
  description = "ECS Fargate API task count (min 2 for multi-AZ HA)."
  type        = number
  default     = 2
}

variable "worker_desired_count" {
  description = "ECS Fargate Celery worker task count."
  type        = number
  default     = 1
}

variable "alert_email" {
  description = "Operations email address subscribed to CloudWatch & Budget SNS alerts."
  type        = string
}

variable "monthly_budget_usd" {
  description = "Monthly AWS budget ceiling (USD) for Tricity Pilot cost-cap alarm."
  type        = string
  default     = "350"
}

variable "cloudfront_waf_acl_arn" {
  description = "Optional AWS WAFv2 Web ACL ARN (us-east-1) attached to CloudFront."
  type        = string
  default     = null
}
