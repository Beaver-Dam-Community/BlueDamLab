"""Evaluate effective permissions for two fictional job functions."""

import csv
from datetime import time
from pathlib import Path

from grading import Check, Operation
from iam_duties import DUTIES, RESOURCES, ROLES, validate


def granted_by(settings, role, action):
    return sorted({name for name in settings["assignments"][role] if action in settings["policies"][name]})


def grade(settings):
    validate(settings)
    results = []
    for role in ROLES:
        for action, allowed_roles in DUTIES.items():
            expected = "allow" if role in allowed_roles else "deny"
            grants = granted_by(settings, role, action)
            if grants:
                evidence = f"Granted by {', '.join(grants)}."
            else:
                evidence = "No assigned policy grants this action."
            hint = (f"Check all policies assigned to {role} for {action}." if expected == "deny"
                    else f"Give {role} the {action} permission through an assigned policy.")
            results.append(Check(f"{role} / {action}", expected, "allow" if grants else "deny", hint, evidence,
                                 Operation(role, action, RESOURCES[action])))
    return results


def access_table(settings):
    validate(settings)
    lines = ["Policy assignments", "Policy | Assigned roles | Actions"]
    for name, actions in sorted(settings["policies"].items()):
        roles = [role for role in ROLES if name in settings["assignments"][role]]
        assigned = ", ".join(roles) or "(unassigned)"
        permissions = ", ".join(dict.fromkeys(actions)) or "(none)"
        lines.append(f"{name} | {assigned} | {permissions}")
    if not settings["policies"]:
        lines.append("(No policies defined.)")

    lines.extend(["", "Shift activity", "UTC | Role / operation | Recorded -> current"])
    with Path(__file__).with_name("handover.csv").open(encoding="utf-8", newline="") as stream:
        records = csv.reader(stream, strict=True)
        try:
            if next(records, None) != ["time_utc", "role", "action", "decision"]:
                raise ValueError("Unexpected column names.")
            for when, role, action, recorded in records:
                time.fromisoformat(when)
                if role not in ROLES or action not in DUTIES or recorded not in ("allow", "deny"):
                    raise ValueError("Unknown role, action or decision.")
                current = "allow" if granted_by(settings, role, action) else "deny"
                lines.append(f"{when} | {role} / {action} | {recorded} -> {current}")
        except (csv.Error, ValueError) as exc:
            raise ValueError(f"Check handover.csv near line {records.line_num}: {exc}") from exc
    return "\n".join(lines)
