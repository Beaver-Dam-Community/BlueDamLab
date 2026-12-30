"""Read a known root output from a local Terraform plan JSON document."""

import re

from lab_json import canonical


def marked(tree):
    pending = [tree]
    while pending:
        value = pending.pop()
        if value is True:
            return True
        if isinstance(value, dict):
            pending.extend(value.values())
        elif isinstance(value, list):
            pending.extend(value)
        elif value is not False:
            raise ValueError("The plan contains an invalid unknown-value or sensitivity marker.")
    return False


def plan_output(document, name):
    if not isinstance(document, dict) or not isinstance(document.get("format_version"), str) or not re.fullmatch(
        r"1\.[0-9]+", document["format_version"]
    ):
        raise ValueError("Select Terraform plan JSON with format_version 1.x.")
    if document.get("errored", False) is not False or document.get("complete", True) is not True:
        raise ValueError("Select a complete Terraform plan that finished without errors.")
    values, changes = document.get("planned_values"), document.get("output_changes")
    if not isinstance(values, dict) or not isinstance(values.get("outputs"), dict) or not isinstance(changes, dict):
        raise ValueError("The plan needs planned_values.outputs and output_changes. Export a saved plan with terraform show -json.")
    output, change = values["outputs"].get(name), changes.get(name)
    if not isinstance(output, dict) or not isinstance(change, dict):
        raise ValueError(f"The plan must contain the root output {name!r} and its proposed change.")
    if change.get("actions") not in (["create"], ["update"], ["no-op"]):
        raise ValueError(f"The plan must retain a value for output {name!r}.")
    if "after_unknown" not in change or marked(change["after_unknown"]):
        raise ValueError(f"The planned output {name!r} must be fully known before grading.")
    if output.get("sensitive") is not False or "after_sensitive" not in change or marked(change["after_sensitive"]):
        raise ValueError(f"Choose a non-sensitive planned output for {name!r}.")
    if output.get("value") is None or "after" not in change or canonical(output["value"]) != canonical(change["after"]):
        raise ValueError(f"The planned value and the proposed result for {name!r} must be present and agree.")
    return output["value"]
