run "scoped_read_and_write" {
  command = plan
  variables {
    staff = [{ effect = "allow", action = "read", folder = "notices" }]
    batch = [{ effect = "allow", action = "write", folder = "output" }]
  }

  assert {
    condition = (
      output.role_policies.staff.Statement[0].Effect == "Allow" &&
      output.role_policies.staff.Statement[0].Action == "s3:GetObject" &&
      output.role_policies.staff.Statement[0].Resource == "arn:aws:s3:::cloud-defense-lab-example/notices/*" &&
      output.role_policies.batch.Statement[0].Action == "s3:PutObject" &&
      output.role_policies.batch.Statement[0].Resource == "arn:aws:s3:::cloud-defense-lab-example/output/*"
    )
    error_message = "Each allowed operation must match the intended object prefix."
  }
}

run "explicit_deny_and_empty_role" {
  command = plan
  variables {
    staff = [
      { effect = "allow", action = "read", folder = "*" },
      { effect = "deny", action = "read", folder = "restricted" },
    ]
    batch = []
  }
  assert {
    condition = (
      output.role_policies.staff.Statement[0].Resource == "arn:aws:s3:::cloud-defense-lab-example/*" &&
      output.role_policies.staff.Statement[1].Effect == "Deny" &&
      output.role_policies.staff.Statement[1].Resource == "arn:aws:s3:::cloud-defense-lab-example/restricted/*" &&
      !contains(keys(output.role_policies), "batch")
    )
    error_message = "Deny must keep its own resource scope, and empty roles should produce no attachment."
  }
}

run "reject_wildcard_bucket_scope" {
  command = plan
  variables {
    bucket_arn = "arn:aws:s3:::*"
    staff      = [{ effect = "allow", action = "read", folder = "*" }]
    batch      = []
  }
  expect_failures = [var.bucket_arn]
}

run "reject_unmodeled_staff_restriction" {
  command = plan
  variables {
    staff = [{ effect = "allow", action = "read", folder = "*", only_on = "weekdays" }]
    batch = []
  }
  expect_failures = [output.role_policies]
}

run "reject_missing_batch_action" {
  command = plan
  variables {
    staff = []
    batch = [{ effect = "allow", folder = "output" }]
  }
  expect_failures = [output.role_policies]
}

run "reject_unknown_object_action" {
  command = plan
  variables {
    staff = []
    batch = [{ effect = "allow", action = "copy", folder = "output" }]
  }
  expect_failures = [output.role_policies]
}
