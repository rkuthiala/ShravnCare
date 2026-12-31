resource "aws_db_subnet_group" "postgres" {
  name       = "av-${var.environment}-pg-subnets"
  subnet_ids = aws_subnet.private[*].id
}

resource "aws_db_parameter_group" "pg16" {
  name   = "av-${var.environment}-pg16-params"
  family = "postgres16"

  parameter {
    name  = "rds.force_ssl"
    value = "1"
  }
  parameter {
    name  = "lock_timeout"
    value = "5000"
  }
}

resource "aws_db_instance" "postgres" {
  identifier                  = "av-${var.environment}-pg16"
  engine                      = "postgres"
  engine_version              = "16.4"
  instance_class              = var.db_instance_class
  allocated_storage           = 50
  max_allocated_storage       = 250
  storage_type                = "gp3"
  storage_encrypted           = true
  multi_az                    = true
  db_name                     = "aarogyavahan"
  username                    = "av_master"
  manage_master_user_password = true
  db_subnet_group_name        = aws_db_subnet_group.postgres.name
  vpc_security_group_ids      = [aws_security_group.data.id]
  parameter_group_name        = aws_db_parameter_group.pg16.name
  backup_retention_period     = 14
  deletion_protection         = var.environment == "production"
  skip_final_snapshot         = var.environment != "production"
  final_snapshot_identifier   = "av-${var.environment}-pg16-final"
  publicly_accessible         = false
}

resource "aws_elasticache_subnet_group" "redis" {
  name       = "av-${var.environment}-redis-subnets"
  subnet_ids = aws_subnet.private[*].id
}

resource "aws_secretsmanager_secret" "app_secrets" {
  name                    = "aarogyavahan/${var.environment}/app-secrets"
  recovery_window_in_days = 30
}

resource "aws_elasticache_replication_group" "redis" {
  replication_group_id       = "av-${var.environment}-redis"
  description                = "AarogyaVahan Redis 7 (Celery, WS pubsub, JTI denylist)"
  engine                     = "redis"
  engine_version             = "7.1"
  node_type                  = var.redis_node_type
  num_cache_clusters         = 2
  automatic_failover_enabled = true
  transit_encryption_enabled = true
  at_rest_encryption_enabled = true
  subnet_group_name          = aws_elasticache_subnet_group.redis.name
  security_group_ids         = [aws_security_group.data.id]
}
