variable "verifier_role_name" {
  description = "Optional friendly name of an existing IAM role in the fixture account that can assume the two exercise roles."
  type        = string
  default     = null

  validation {
    condition     = var.verifier_role_name == null || can(regex("^[A-Za-z0-9+=,.@_-]{1,64}$", var.verifier_role_name))
    error_message = "Supply one IAM role name, such as lab-verifier."
  }
}

data "aws_iam_role" "verifier" {
  count = var.verifier_role_name == null ? 0 : 1
  name  = var.verifier_role_name
}

locals {
  exercise_roles = var.verifier_role_name == null ? toset([]) : toset(["staff", "batch"])
}

resource "aws_iam_role" "exercise" {
  for_each    = local.exercise_roles
  name_prefix = "cdl-s3-001-${each.key}-"
  tags        = local.tags

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sts:AssumeRole"
      Principal = { AWS = data.aws_iam_role.verifier[0].arn }
    }]
  })
}

resource "aws_iam_role_policy" "objects" {
  for_each = {
    for role in local.exercise_roles : role => module.policies.role_policies[role]
    if length(local.settings[role]) > 0
  }
  name   = "exercise-objects"
  role   = aws_iam_role.exercise[each.key].name
  policy = jsonencode(each.value)
}

output "exercise_role_arns" {
  description = "ARN of each configured exercise role, keyed by staff or batch."
  value       = { for name, role in aws_iam_role.exercise : name => role.arn }
}
