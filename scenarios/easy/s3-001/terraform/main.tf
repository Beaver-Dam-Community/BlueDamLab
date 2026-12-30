terraform {
  required_version = ">= 1.6, < 2.0"
}

# Keep every rule key until validation. Object conversion would discard extra restrictions.
variable "staff" {
  type     = list(map(string))
  nullable = false
}

variable "batch" {
  type     = list(map(string))
  nullable = false
}

variable "bucket_arn" {
  description = "ARN of the single S3 bucket whose objects these policies cover."
  type        = string
  default     = "arn:aws:s3:::cloud-defense-lab-example"
  nullable    = false

  validation {
    condition     = can(regex("^arn:[a-z0-9-]+:s3:::[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]$", var.bucket_arn))
    error_message = "Use one S3 bucket ARN without an object path or wildcards."
  }
}

locals {
  roles   = { staff = var.staff, batch = var.batch }
  actions = { read = "s3:GetObject", write = "s3:PutObject" }
  effects = { allow = "Allow", deny = "Deny" }
  paths = {
    "*"        = "*"
    notices    = "notices/*"
    restricted = "restricted/*"
    output     = "output/*"
  }
}

output "role_policies" {
  description = "Identity policies for the selected bucket. Roles with no rules have no policy to attach."
  precondition {
    condition = try(alltrue(flatten([
      for rules in values(local.roles) : [
        for rule in rules : (
          toset(keys(rule)) == toset(["effect", "action", "folder"]) &&
          contains(keys(local.effects), rule.effect) &&
          contains(keys(local.actions), rule.action) &&
          contains(keys(local.paths), rule.folder)
        )
      ]
    ])), false)
    error_message = "Each rule must contain only effect, action and folder, with a supported value for every field."
  }
  value = {
    for role, rules in local.roles : role => {
      Version = "2012-10-17"
      Statement = [
        for rule in rules : {
          Effect   = local.effects[rule.effect]
          Action   = local.actions[rule.action]
          Resource = "${var.bucket_arn}/${local.paths[rule.folder]}"
        }
      ]
    } if length(rules) > 0
  }
}
