terraform {
  required_version = ">= 1.6, < 2.0"
}

variable "inbound" {
  description = "IPv4 TCP permissions in the compact storefront exercise format."
  type        = any
  nullable    = false

  validation {
    condition = try(can(concat(var.inbound, [])) && alltrue([
      for rule in var.inbound : (
        toset(keys(rule)) == toset(["port", "source"]) &&
        jsonencode(rule.port) == tostring(rule.port) &&
        floor(rule.port) == rule.port && rule.port >= 1 && rule.port <= 65535 &&
        can(cidrnetmask(rule.source)) && cidrhost(rule.source, 0) == split("/", rule.source)[0]
      )
    ]), false)
    error_message = "Each inbound rule must have one integer port from 1 to 65535 and one canonical IPv4 source network."
  }
}

locals {
  # Both fictional groups are attached to the same storefront interface.
  groups = [
    { id = "sg-000000000000000a1", admin = false },
    { id = "sg-000000000000000a2", admin = true },
  ]
}

output "security_groups" {
  description = "The two attached groups in the ingress format accepted by the network exercise."
  value = {
    SecurityGroups = [
      for group in local.groups : {
        GroupId = group.id
        IpPermissions = [
          for rule in var.inbound : {
            IpProtocol = "tcp"
            FromPort   = rule.port
            ToPort     = rule.port
            IpRanges   = [{ CidrIp = rule.source }]
          } if(rule.port == 22) == group.admin
        ]
      }
    ]
  }
}
