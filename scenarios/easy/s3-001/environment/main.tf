terraform {
  required_version = ">= 1.7, < 2.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
}

resource "aws_s3_bucket" "reports" {
  bucket_prefix = "cdl-s3-001-"
  force_destroy = false

  tags = local.tags

  lifecycle {
    precondition {
      # Terraform's object conversion would otherwise discard unknown rule fields.
      condition = try(
        toset(keys(local.settings)) == toset(["staff", "batch"]) &&
        alltrue(flatten([
          for rules in values(local.settings) : [
            for rule in rules : toset(keys(rule)) == toset(["effect", "action", "folder"])
          ]
        ])), false
      )
      error_message = "Provide staff and batch rule lists with only effect, action and folder in each rule."
    }
  }
}

resource "aws_s3_bucket_public_access_block" "reports" {
  bucket                  = aws_s3_bucket.reports.id
  block_public_acls       = true
  ignore_public_acls      = true
  block_public_policy     = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_ownership_controls" "reports" {
  bucket = aws_s3_bucket.reports.id
  rule {
    object_ownership = "BucketOwnerEnforced"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "reports" {
  bucket = aws_s3_bucket.reports.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_object" "seed" {
  for_each = jsondecode(file("${path.module}/../objects.json"))

  bucket       = aws_s3_bucket.reports.id
  key          = each.key
  content      = each.value
  content_type = "text/plain"
  depends_on = [
    aws_s3_bucket_public_access_block.reports,
    aws_s3_bucket_ownership_controls.reports,
    aws_s3_bucket_server_side_encryption_configuration.reports,
  ]
}

variable "settings_file" {
  description = "Optional path to a learner's S3 settings file. The default uses the scenario starter."
  type        = string
  default     = null
}

locals {
  settings = jsondecode(file(var.settings_file == null ? "${path.module}/../starter.json" : var.settings_file))
  tags = {
    Project  = "Cloud Defense Lab"
    Scenario = "s3-001"
  }
}

module "policies" {
  source     = "../terraform"
  bucket_arn = aws_s3_bucket.reports.arn
  staff      = local.settings.staff
  batch      = local.settings.batch
}

output "role_policies" {
  description = "Staff and batch policies scoped to this fixture's bucket."
  value       = module.policies.role_policies
}
