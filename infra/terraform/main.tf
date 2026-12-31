terraform {
  required_version = ">= 1.7.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.75"
    }
  }

  # Configure remote encrypted S3 + DynamoDB state before first production apply
  # backend "s3" {
  #   bucket         = "aarogyavahan-tfstate-ap-south-1"
  #   key            = "tricity-prod/terraform.tfstate"
  #   region         = "ap-south-1"
  #   encrypt        = true
  #   dynamodb_table = "aarogyavahan-tfstate-locks"
  # }
}

provider "aws" {
  region = var.aws_region
  default_tags {
    tags = {
      Project     = "AarogyaVahan"
      Environment = var.environment
      ManagedBy   = "Terraform"
      RegionScope = "tricity-pilot"
      Compliance  = "DPDP-2023"
    }
  }
}

provider "aws" {
  alias  = "dr"
  region = var.aws_dr_region
  default_tags {
    tags = {
      Project     = "AarogyaVahan"
      Environment = var.environment
      ManagedBy   = "Terraform"
      Role        = "disaster-recovery"
    }
  }
}
