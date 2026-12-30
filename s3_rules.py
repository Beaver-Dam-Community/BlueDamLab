"""The compact S3 rule format shared by the grader and browser editor."""

import re
from itertools import product


FOLDERS = ("restricted", "notices", "output")
ROLES = ("staff", "batch")
FIELDS = {
    "effect": ("allow", "deny"),
    "action": ("read", "write"),
    "folder": (*FOLDERS, "*"),
}


def validate(policy: dict) -> None:
    if not isinstance(policy, dict) or set(policy) != set(ROLES):
        raise ValueError("Provide a rule list for each role: staff and batch.")
    for role, rules in policy.items():
        if not isinstance(rules, list):
            raise ValueError(f"Rules for {role} must be a JSON array.")
        for index, rule in enumerate(rules, start=1):
            if not isinstance(rule, dict) or rule.keys() != FIELDS.keys():
                raise ValueError(f"Rule {index} for {role} must contain effect, action and folder.")
            for field, choices in FIELDS.items():
                if rule[field] not in choices:
                    raise ValueError(f"Rule {index} for {role}: choose one of {', '.join(choices)} for {field}.")


def evaluate_rules(rules: list, action: str, folder: str) -> tuple[str, str]:
    matched = []
    for number, rule in enumerate(rules, 1):
        if rule["action"] == action and rule["folder"] in (folder, "*"):
            matched.append((rule.get("statement", number), rule["effect"]))
    if not matched:
        return "deny", "Default deny: no matching rule."
    detail = ", ".join(f"#{number} {effect}" for number, effect in dict.fromkeys(matched))
    if any(effect == "deny" for _, effect in matched):
        return "deny", f"Explicit deny. Matching rules: {detail}."
    return "allow", f"Matching rules: {detail}."


def folder_permissions(policy: dict) -> dict:
    validate(policy)
    return {(role, action, folder): evaluate_rules(policy[role], action, folder)[0]
            for role, action, folder in product(ROLES, FIELDS["action"], FOLDERS)}


def folder_table(policy: dict, graded) -> str:
    permissions = folder_permissions(policy)
    columns = "{:<8} {:<6} {:<11} {:<8} {}"
    lines = ["Effective folder permissions", columns.format("Role", "Action", *FOLDERS)]
    for role in ("staff", "batch"):
        for action in FIELDS["action"]:
            cells = []
            for folder in FOLDERS:
                outcome = permissions[(role, action, folder)]
                cells.append(outcome + ("*" if (role, action, folder) in graded else ""))
            lines.append(columns.format(role, action, *cells))
    lines.append("* The grade exercises this operation on a local object.")
    return "\n".join(lines)


def folder_changes(policy: dict, previous: dict, graded) -> str:
    current = folder_permissions(policy)
    prior = folder_permissions(previous)
    changes = []
    outside = "outside the three graded operations" if len(graded) == 3 else "outside the graded operations"
    for (role, action, folder), after in current.items():
        before = prior[(role, action, folder)]
        if before != after:
            scope = "graded operation" if (role, action, folder) in graded else outside
            changes.append(f"  {role} {action} {folder}: {before} -> {after} ({scope})")
    return "\n".join(changes) or "  No permission changed across the twelve modeled operations."


def iam_values(value, choices, field, *, ignore_case=False):
    values = value if isinstance(value, list) else [value]
    if not values or not all(isinstance(item, str) for item in values):
        raise ValueError(f"{field} requires a string or a nonempty array of strings.")
    selected = []
    for item in values:
        key = item.lower() if ignore_case else item
        if key not in choices:
            raise ValueError(f"Unsupported {field} value for this exercise: {item}")
        selected.append(choices[key])
    return list(dict.fromkeys(selected))


def iam_rules(documents: dict, bucket_arn: str) -> dict:
    """Interpret the exercise's S3 identity-policy subset for one expected bucket."""
    if not re.fullmatch(r"arn:[a-z0-9-]+:s3:::[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]", bucket_arn):
        raise ValueError("Use one S3 bucket ARN without an object path or wildcards.")
    policy = {"staff": [], "batch": []}
    if not isinstance(documents, dict) or documents.keys() - policy.keys():
        raise ValueError("Use the role map from the S3 preview, with staff and/or batch documents.")
    actions = {"s3:getobject": "read", "s3:putobject": "write"}
    resources = {f"{bucket_arn}/{folder}/*": folder for folder in FOLDERS}
    resources[f"{bucket_arn}/*"] = "*"
    for role, document in documents.items():
        if not isinstance(document, dict) or set(document) != {"Version", "Statement"}:
            raise ValueError(f"The {role} policy must contain Version and Statement.")
        if document["Version"] != "2012-10-17":
            raise ValueError(f"Use policy Version 2012-10-17 for {role}.")
        statements = document["Statement"]
        if isinstance(statements, dict):
            statements = [statements]
        if not isinstance(statements, list) or not statements:
            raise ValueError(f"Provide at least one Statement for {role}, or omit that role.")
        sids = set()
        for number, statement in enumerate(statements, 1):
            location = f"{role} statement #{number}"
            required = {"Effect", "Action", "Resource"}
            if not isinstance(statement, dict):
                raise ValueError(f"{location} must be an object.")
            unsupported = statement.keys() - required - {"Sid"}
            if unsupported:
                raise ValueError(f"{location}: unsupported fields: {', '.join(sorted(unsupported))}.")
            if not required.issubset(statement):
                raise ValueError(f"{location} requires Effect, Action and Resource.")
            if "Sid" in statement:
                sid = statement["Sid"]
                if not isinstance(sid, str) or not sid.isascii() or not sid.isalnum() or sid in sids:
                    raise ValueError(f"{location}: Sid must be unique alphanumeric text within this role.")
                sids.add(sid)
            effect = statement["Effect"]
            if effect not in ("Allow", "Deny"):
                raise ValueError(f"{location}: Effect must be Allow or Deny.")
            operations = iam_values(statement["Action"], actions, f"{location} Action", ignore_case=True)
            folders = iam_values(statement["Resource"], resources, f"{location} Resource")
            for action, folder in product(operations, folders):
                policy[role].append({
                    "effect": effect.lower(), "action": action, "folder": folder, "statement": number,
                })
    return policy
