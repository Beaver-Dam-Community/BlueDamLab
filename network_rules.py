"""Read the local storefront exercise settings in compact or security group format."""

from ipaddress import IPv4Address, IPv4Network


ATTACHED = {"sg-000000000000000a1", "sg-000000000000000a2"}


def source_network(source, label):
    if not isinstance(source, str) or "/" not in source:
        raise ValueError(f"{label}: provide an IPv4 network with a prefix length.")
    try:
        return IPv4Network(source, strict=True)
    except ValueError as exc:
        raise ValueError(f"{label}: check the IPv4 network address and prefix length.") from exc


def simple_rules(settings):
    if not isinstance(settings, dict) or set(settings) != {"inbound"} or not isinstance(settings["inbound"], list):
        raise ValueError("Provide an inbound array of TCP rules.")
    for index, rule in enumerate(settings["inbound"], 1):
        if not isinstance(rule, dict) or set(rule) != {"port", "source"}:
            raise ValueError(f"Rule {index} must contain port and source.")
        port, source = rule["port"], rule["source"]
        if type(port) is not int or not 1 <= port <= 65535:
            raise ValueError(f"Rule {index}: port must be an integer between 1 and 65535.")
        yield port, port, source_network(source, f"Rule {index}"), ""


def group_permission(row, label):
    fields = {"IpProtocol", "FromPort", "ToPort", "IpRanges", "Ipv6Ranges", "PrefixListIds", "UserIdGroupPairs"}
    if not isinstance(row, dict) or row.keys() - fields:
        raise ValueError(f"{label}: use the IPv4 ingress permission fields shown in the sample.")
    for field in ("Ipv6Ranges", "PrefixListIds", "UserIdGroupPairs"):
        if field in row and row[field] != []:
            raise ValueError(f"{label}: {field} must be empty for this IPv4 CIDR exercise.")
    protocol = row.get("IpProtocol")
    if protocol == "-1":
        if any(type(row[field]) is not int for field in ("FromPort", "ToPort") if field in row):
            raise ValueError(f"{label}: supplied FromPort and ToPort fields must be integers.")
        first, last = 0, 65535
    elif protocol in ("tcp", "6"):
        first, last = row.get("FromPort"), row.get("ToPort")
        if type(first) is not int or type(last) is not int or not 0 <= first <= last <= 65535:
            raise ValueError(f"{label}: supply a TCP port range from 0 to 65535 with FromPort <= ToPort.")
    else:
        raise ValueError(f"{label}: this exercise accepts TCP or all protocols (-1).")
    sources = row.get("IpRanges")
    if not isinstance(sources, list) or not sources:
        raise ValueError(f"{label}: IpRanges must contain at least one IPv4 CIDR.")
    for source in sources:
        if (not isinstance(source, dict) or source.keys() - {"CidrIp", "Description"}
                or not isinstance(source.get("Description", ""), str)):
            raise ValueError(f"{label}: each IpRanges entry requires CidrIp and accepts an optional Description.")
        cidr = source.get("CidrIp")
        prefix = cidr.partition("/")[2] if isinstance(cidr, str) else ""
        if not (prefix.isascii() and prefix.isdecimal()):
            raise ValueError(f"{label}: CidrIp requires an IPv4 address with a numeric prefix length.")
        yield first, last, source_network(cidr, label), label


def group_rules(settings):
    groups = settings["SecurityGroups"]
    if set(settings) != {"SecurityGroups"} or not isinstance(groups, list):
        raise ValueError("Supply a complete SecurityGroups array for the two attached groups.")
    seen = set()
    for group in groups:
        if not isinstance(group, dict) or set(group) != {"GroupId", "IpPermissions"}:
            raise ValueError("Each group requires GroupId and IpPermissions.")
        group_id, permissions = group["GroupId"], group["IpPermissions"]
        if not isinstance(group_id, str) or group_id not in ATTACHED or group_id in seen:
            raise ValueError("Include each of the two attached group IDs exactly once.")
        seen.add(group_id)
        if not isinstance(permissions, list):
            raise ValueError(f"{group_id}: IpPermissions must be an array.")
        for index, permission in enumerate(permissions, 1):
            yield from group_permission(permission, f"{group_id} rule {index}")
    if seen != ATTACHED:
        raise ValueError("Include both attached groups. Keep IpPermissions empty when a group has no ingress rules.")


def trace_connection(settings, client, port):
    """Find all inbound rules that admit one IPv4/TCP connection in the exercise."""
    try:
        address = IPv4Address(client)
    except ValueError as exc:
        raise ValueError("Enter one client IPv4 address, such as 10.24.8.10.") from exc
    if not isinstance(port, str) or not port.isascii() or not port.isdecimal() or len(port) > 5 or int(port) > 65535:
        raise ValueError("Enter a TCP port from 0 to 65535.")
    number = int(port)
    native = isinstance(settings, dict) and "SecurityGroups" in settings
    rules = group_rules(settings) if native else simple_rules(settings)
    matches = []
    for index, (first, last, network, label) in enumerate(rules, 1):
        if first <= number <= last and address in network:
            matches.append({"rule": label or f"Rule {index}", "first_port": first, "last_port": last,
                            "source": str(network)})
    return {"client_ipv4": str(address), "tcp_port": number, "decision": "allowed" if matches else "blocked",
            "matching_rules": matches}
