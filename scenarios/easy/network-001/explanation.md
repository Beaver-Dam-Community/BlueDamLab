# Apply a separate source range to each service

The storefront needs HTTPS from the whole IPv4 address space. Its public reach does not imply that the administrative service needs the same audience. Narrow the SSH rule to the operations VPN while keeping the storefront rule.

Removing SSH entirely blocks operators too. Allowing one operator's address gets that operator through, but does not cover the rest of the VPN. Adding a narrow rule beside a broad SSH rule also leaves the service exposed because matching allow rules combine.

The grader merges overlapping and adjacent allowed networks before it checks coverage. Two adjacent halves of the VPN work just as well as a single rule for the full VPN. A management range that extends even one subnet beyond the VPN fails the outside-access check.

In the two-group snapshot, rule 1 of the group ending in `a2` admits ports 22 through 24 from the retired office. The primary group already covers the active VPN and the storefront. Set the maintenance group's `IpPermissions` to an empty array and regrade. Outside SSH access and the two additional open ports should disappear together.
