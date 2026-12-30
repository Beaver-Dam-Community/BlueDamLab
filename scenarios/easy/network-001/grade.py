"""Check reachability by comparing the sets of allowed IPv4 source networks."""

from ipaddress import IPv4Address, IPv4Network, collapse_addresses

from grading import Check
from network_rules import group_rules, simple_rules, trace_connection


VPN = IPv4Network("10.24.8.0/24")
INTERNET = IPv4Network("0.0.0.0/0")
TERRAFORM_OUTPUT = "security_groups"


def coverage(service, required, networks):
    """Count the covered addresses and identify the first gap in sorted, disjoint ranges."""
    first = int(required.network_address)
    last = int(required.broadcast_address)
    next_address = first
    covered = 0
    first_gap = None
    for network in networks:
        start = max(int(network.network_address), first)
        end = min(int(network.broadcast_address), last)
        if end < start:
            continue
        if first_gap is None and start > next_address:
            first_gap = next_address
        covered += end - start + 1
        next_address = end + 1
    if first_gap is None and next_address <= last:
        first_gap = next_address
    evidence = f"{service} covers {covered:,} of {required.num_addresses:,} addresses in {required}."
    if first_gap is not None:
        evidence += f" First uncovered address: {IPv4Address(first_gap)}."
    return "full coverage" if first_gap is None else "incomplete", evidence


def preview_variables(settings):
    if isinstance(settings, dict) and "SecurityGroups" in settings:
        raise ValueError("Preview renders compact inbound settings. Use grade to check an existing security group snapshot.")
    return {"inbound": [{"port": first, "source": str(net)} for first, _, net, _ in simple_rules(settings)]}


def other_ports(ranges):
    intervals = []
    for first, last in ranges:
        for lower, upper in ((0, 21), (23, 442), (444, 65535)):
            start, end = max(first, lower), min(last, upper)
            if start <= end:
                intervals.append((start, end))
    merged = []
    for start, end in sorted(intervals):
        if merged and start <= merged[-1][1] + 1:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return [str(start) if start == end else f"{start}-{end}" for start, end in merged]


def grade(settings):
    native = isinstance(settings, dict) and "SecurityGroups" in settings
    rules = list(group_rules(settings) if native else simple_rules(settings))
    ssh = list(collapse_addresses(net for first, last, net, _ in rules if first <= 22 <= last))
    https = list(collapse_addresses(net for first, last, net, _ in rules if first <= 443 <= last))
    ranges = {(first, last) for first, last, _, _ in rules}
    additional_ports = (other_ports(ranges) if native else
                        [str(port) for port, _ in sorted(ranges) if port not in (22, 443)])
    outside = [str(network) for network in ssh if not network.subnet_of(VPN)]
    public_access, public_evidence = coverage("HTTPS", INTERNET, https)
    vpn_access, vpn_evidence = coverage("SSH", VPN, ssh)
    outside_evidence = ("SSH ranges extending outside the VPN: " + ", ".join(outside)
                        if outside else "All SSH ranges are inside the VPN.")
    if native and outside:
        granting = sorted({label for first, last, net, label in rules if first <= 22 <= last and not net.subnet_of(VPN)})
        outside_evidence += ". Granted by " + ", ".join(granting) + "."
    return [
        Check("Storefront reachable across IPv4", "full coverage", public_access,
              "Keep the complete public IPv4 range on port 443.", public_evidence),
        Check("All VPN operators can use SSH", "full coverage", vpn_access,
              "The SSH rules need to cover the whole operations VPN.", vpn_evidence),
        Check("SSH access outside the VPN", "blocked", "permitted" if outside else "blocked",
              "Remove or narrow every SSH rule that extends outside the VPN.",
              outside_evidence),
        Check("Other TCP ports", "closed", "open" if additional_ports else "closed",
              "The storefront and operations VPN only require ports 443 and 22.",
              "Additional ports: " + ", ".join(additional_ports) if additional_ports else "No other ports have rules."),
    ]
