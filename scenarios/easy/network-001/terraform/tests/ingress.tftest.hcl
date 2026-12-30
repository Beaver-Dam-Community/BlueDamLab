run "route_web_and_management_rules_to_attached_groups" {
  command = plan
  variables {
    inbound = [
      { port = 443, source = "0.0.0.0/0" },
      { port = 22, source = "10.24.8.0/25" },
      { port = 22, source = "10.24.8.128/25" },
    ]
  }
  assert {
    condition = (
      output.security_groups.SecurityGroups[0].GroupId == "sg-000000000000000a1" &&
      length(output.security_groups.SecurityGroups[0].IpPermissions) == 1 &&
      output.security_groups.SecurityGroups[0].IpPermissions[0].FromPort == 443 &&
      output.security_groups.SecurityGroups[0].IpPermissions[0].IpRanges[0].CidrIp == "0.0.0.0/0" &&
      output.security_groups.SecurityGroups[1].GroupId == "sg-000000000000000a2" &&
      length(output.security_groups.SecurityGroups[1].IpPermissions) == 2 &&
      output.security_groups.SecurityGroups[1].IpPermissions[1].IpRanges[0].CidrIp == "10.24.8.128/25"
    )
    error_message = "Render every source and preserve the two group attachments."
  }
}

run "keep_empty_attachments" {
  command = plan
  variables { inbound = [] }
  assert {
    condition = (
      length(output.security_groups.SecurityGroups) == 2 &&
      alltrue([for group in output.security_groups.SecurityGroups : length(group.IpPermissions) == 0])
    )
    error_message = "Two groups with no inbound permissions should still be visible."
  }
}

run "reject_unmodeled_source_limit" {
  command = plan
  variables { inbound = [{ port = 22, source = "10.24.8.0/24", weekdays = true }] }
  expect_failures = [var.inbound]
}

run "reject_noncanonical_source" {
  command = plan
  variables { inbound = [{ port = 22, source = "10.24.8.23/24" }] }
  expect_failures = [var.inbound]
}

run "reject_string_port" {
  command = plan
  variables { inbound = [{ port = "443", source = "0.0.0.0/0" }] }
  expect_failures = [var.inbound]
}
