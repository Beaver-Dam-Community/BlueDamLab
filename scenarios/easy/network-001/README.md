# Keep the storefront public and the admin port private

A storefront has one public HTTPS endpoint. Operators also need SSH access from their VPN. The current rules accept administrative connections from any IPv4 address. Edit the inbound rules to meet all four requirements.

| Traffic | Required access |
|---|---|
| TCP 443 | Allow every IPv4 source to reach the storefront. |
| TCP 22 from `10.24.8.0/24` | Allow the entire operations VPN range. |
| TCP 22 from outside the VPN | Deny every source outside that range. |
| Other TCP ports | Keep them closed. |

## Edit the rules

Each entry in `inbound` allows one `port` from a `source` network. Enter the port as an integer from 1 to 65535. Use an IPv4 network address with a prefix length, such as `192.0.2.128/25`. Rules combine by union. Traffic that matches no entry is denied. An empty list closes every port.

The grader evaluates address ranges locally, including multiple adjacent ranges that together cover a required network. If coverage is incomplete, the evidence shows an address that your rules leave out. For example, permitting only `10.24.8.0/25` for SSH leaves `10.24.8.128` uncovered. The model covers inbound IPv4 TCP rules for this exercise. It sends no packets.

The public web and restricted administration requirements are adapted from AWS security group guidance. The network and storefront are fictional. [AWS security group rule examples](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/security-group-rules-reference.html)

In the browser, select **Edit inbound rules** to change a port or IPv4 source in the compact settings. You can remove an existing row or fill in **Add a rule**. Select **Apply and grade** to check the result, or **Return without changes** to recover the draft you opened.

## Review two attached security groups

The storefront interface has two groups attached. The primary group already admits HTTPS and limits SSH to the VPN. A maintenance group still contains a rule for a retired office. Open **Two attached security groups** under **Practice samples** or grade the snapshot from the command line. Find the group and rule responsible for any additional access. [Storefront security group snapshot](security-groups.json)

```console
python lab.py grade network-001 --settings scenarios/easy/network-001/security-groups.json
```

Copy the snapshot to your draft. Keep both group IDs so the grader can account for every attachment. You can empty a group's `IpPermissions` if it needs no inbound rules. Consider what happens when each group allows half the VPN, or when one group permits a range of ports that includes SSH. Rules across attached groups combine. [AWS security group rule behavior](https://docs.aws.amazon.com/vpc/latest/userguide/security-group-rules.html)

This exercise accepts the `GroupId` and `IpPermissions` fields shown in the sample. Each permission uses IPv4 CIDRs in `IpRanges`. TCP (or protocol number `"6"`) uses an inclusive port range. The all-protocol value `"-1"` covers every TCP port regardless of the supplied port numbers. Keep any IPv6, prefix-list or group-reference arrays empty. The four checks measure inbound IPv4 TCP access at the security group layer. [EC2 IP permission fields](https://docs.aws.amazon.com/AWSEC2/latest/APIReference/API_IpPermission.html) · [EC2 IPv4 ranges](https://docs.aws.amazon.com/AWSEC2/latest/APIReference/API_IpRange.html)

When you open the snapshot in **Edit inbound rules**, each group lists its port ranges, IPv4 sources and descriptions. Keep or remove individual permissions. To narrow a permission, remove it and enter its replacement in that group's **Add a rule** row.

### Trace one connection

Expand **Trace a connection** beneath the settings box. Enter a client IPv4 address and a TCP port, then select **Check connection**. The result lists every matching rule in the current draft. Try the last address in the retired office range, `192.0.2.15`, on port 24. Then repeat with `192.0.2.16`. The four graded checks still evaluate full address and port ranges.

```console
python lab.py preview network-001 --settings scenarios/easy/network-001/security-groups.json --connection 192.0.2.15 24
```

### Render your compact rules with Terraform

After starting the exercise, you can render your current `inbound` rules into the same two-group format. The local Terraform module assigns port 22 to the management group and the other ports to the storefront group. It uses no provider and creates no resources. Terraform 1.x, version 1.6 or later, is needed only for this conversion.

```console
python lab.py preview network-001 > storefront-groups.json
python lab.py grade network-001 --settings storefront-groups.json --compare
```

The rendered snapshot should give the same four access decisions as the compact settings. You can edit a copy to explore how both groups contribute to the interface's access. [Terraform module](terraform/main.tf)

To retain the plan itself, add `--plan-json` to the preview command. Pass the resulting file to `grade network-001 --plan FILE` to check its `security_groups` root output.
