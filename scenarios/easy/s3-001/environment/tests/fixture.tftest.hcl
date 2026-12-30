mock_provider "aws" {
  mock_resource "aws_s3_bucket" {
    defaults = { arn = "arn:aws:s3:::cdl-mock-reports" }
  }

  mock_data "aws_iam_role" {
    defaults = { arn = "arn:aws:iam::111122223333:role/quality/lab-verifier" }
  }
}

run "private_storage" {
  command = plan

  assert {
    condition = (
      length(data.aws_iam_role.verifier) == 0 &&
      length(aws_iam_role.exercise) == 0 &&
      length(aws_iam_role_policy.objects) == 0 &&
      length(output.exercise_role_arns) == 0
    )
    error_message = "The default storage fixture must leave role lookup and creation disabled."
  }

  assert {
    condition = (
      aws_s3_bucket_public_access_block.reports.block_public_acls &&
      aws_s3_bucket_public_access_block.reports.ignore_public_acls &&
      aws_s3_bucket_public_access_block.reports.block_public_policy &&
      aws_s3_bucket_public_access_block.reports.restrict_public_buckets &&
      one(aws_s3_bucket_ownership_controls.reports.rule).object_ownership == "BucketOwnerEnforced"
    )
    error_message = "Keep bucket-owner control and enable all four public access blocks."
  }

  assert {
    condition = (
      one(one(aws_s3_bucket_server_side_encryption_configuration.reports.rule).apply_server_side_encryption_by_default).sse_algorithm == "AES256" &&
      !aws_s3_bucket.reports.force_destroy
    )
    error_message = "Use default AES256 encryption and retain objects on an attempted nonempty bucket deletion."
  }
}

run "initial_objects" {
  command = plan

  assert {
    condition = (
      toset(keys(aws_s3_object.seed)) == toset(["restricted/monthly.txt", "notices/service.txt"]) &&
      aws_s3_object.seed["restricted/monthly.txt"].key == "restricted/monthly.txt" &&
      aws_s3_object.seed["restricted/monthly.txt"].content == "internal example report\n" &&
      aws_s3_object.seed["notices/service.txt"].key == "notices/service.txt" &&
      aws_s3_object.seed["notices/service.txt"].content == "Scheduled maintenance: Sunday\n"
    )
    error_message = "Seed the expected report and notice. The nightly output must start absent."
  }
}

run "starter_policy_resources" {
  command = apply

  assert {
    condition = (
      output.role_policies.staff.Statement[0].Resource == "arn:aws:s3:::cdl-mock-reports/*" &&
      output.role_policies.staff.Statement[0].Action == "s3:GetObject" &&
      output.role_policies.batch.Statement[0].Resource == "arn:aws:s3:::cdl-mock-reports/output/*" &&
      output.role_policies.batch.Statement[0].Action == "s3:PutObject"
    )
    error_message = "Both policies must use the fixture bucket's ARN and the starter's object paths."
  }
}

run "edited_policy_resources" {
  command = apply

  variables {
    settings_file = "tests/notices-only.json"
  }

  assert {
    condition = (
      length(output.role_policies.staff.Statement) == 1 &&
      output.role_policies.staff.Statement[0].Resource == "arn:aws:s3:::cdl-mock-reports/notices/*" &&
      output.role_policies.batch == run.starter_policy_resources.role_policies.batch
    )
    error_message = "Narrowing staff access to notices must preserve the batch policy."
  }
}

run "reject_unmodeled_rule_fields" {
  command = plan
  variables {
    settings_file = "tests/unknown-rule-field.json"
  }
  expect_failures = [aws_s3_bucket.reports]
}

run "separate_staff_and_batch_roles" {
  command = apply

  variables {
    verifier_role_name = "lab-verifier"
    settings_file      = "tests/notices-only.json"
  }

  assert {
    condition = (
      data.aws_iam_role.verifier[0].name == "lab-verifier" &&
      toset(keys(aws_iam_role.exercise)) == toset(["staff", "batch"]) &&
      toset(keys(aws_iam_role_policy.objects)) == toset(["staff", "batch"]) &&
      toset(keys(output.exercise_role_arns)) == toset(["staff", "batch"]) &&
      alltrue([for key, role in aws_iam_role.exercise :
        role.name_prefix == "cdl-s3-001-${key}-" &&
        output.exercise_role_arns[key] == role.arn &&
        aws_iam_role_policy.objects[key].role == role.name &&
        jsondecode(aws_iam_role_policy.objects[key].policy) == output.role_policies[key]
      ])
    )
    error_message = "Attach each rendered object policy to its corresponding exercise role."
  }

  assert {
    condition = alltrue([for role in aws_iam_role.exercise :
      jsondecode(role.assume_role_policy) == {
        Version = "2012-10-17"
        Statement = [{
          Action    = "sts:AssumeRole"
          Effect    = "Allow"
          Principal = { AWS = "arn:aws:iam::111122223333:role/quality/lab-verifier" }
        }]
      }
    ])
    error_message = "Each role must trust only the verifier resolved in this account, including its IAM path."
  }
}

run "remove_staff_permissions" {
  command = apply
  variables {
    verifier_role_name = "lab-verifier"
    settings_file      = "tests/no-staff-access.json"
  }

  assert {
    condition = (
      toset(keys(output.exercise_role_arns)) == toset(["staff", "batch"]) &&
      toset(keys(aws_iam_role_policy.objects)) == toset(["batch"]) &&
      jsondecode(aws_iam_role_policy.objects["batch"].policy) == run.separate_staff_and_batch_roles.role_policies.batch
    )
    error_message = "Clearing staff rules must remove its object policy and preserve the batch policy."
  }
}

run "disable_exercise_roles" {
  command = apply
  assert {
    condition = (
      length(aws_iam_role.exercise) == 0 && length(aws_iam_role_policy.objects) == 0 &&
      length(output.exercise_role_arns) == 0 && length(aws_s3_object.seed) == 2
    )
    error_message = "Removing the verifier must remove both roles and their policies while retaining the seed data."
  }
}

run "reject_account_wide_verifier" {
  command = plan
  variables {
    verifier_role_name = "arn:aws:iam::111122223333:root"
  }
  expect_failures = [var.verifier_role_name]
}
