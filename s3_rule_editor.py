"""Render and read the local S3 form using the grader's compact rule format."""

from lab_json import decode_json
from rule_form import rule_form
from s3_rules import FIELDS, ROLES, validate


def rule_row(role, number, rule=None):
    parts = [f'<fieldset class="rule-row"><legend>{f"Rule {number}" if rule else "Add a rule"}</legend>',
             '<div class="rule-fields">']
    for field, choices in FIELDS.items():
        current = rule[field] if rule else ""
        parts.append(f'<label>{field.title()}<select name="{role}-{field}">')
        if field == "effect" and not rule:
            parts.append('<option value="" selected>Skip new rule</option>')
        for value in choices:
            selected = " selected" if value == current else ""
            label = "All folders (*)" if value == "*" else value.title()
            parts.append(f'<option value="{value}"{selected}>{label}</option>')
        if field == "effect" and rule:
            parts.append('<option value="remove">Remove rule</option>')
        parts.append("</select></label>")
    return "".join([*parts, "</div></fieldset>"])


def editor_page(draft, token, opened, common_styles, *, path=None):
    policy = decode_json(draft, "settings.json")
    validate(policy)
    parts = []
    for role in ROLES:
        rows = policy[role]
        parts.extend([f'<section aria-labelledby="{role}-rules"><h2 id="{role}-rules">{role.title()} rules</h2>',
                      f'<input type="hidden" name="{role}-count" value="{len(rows)}">'])
        parts.extend(rule_row(role, index, rule) for index, rule in enumerate(rows, 1))
        parts.extend([rule_row(role, len(rows) + 1), "</section>"])
    scenario = path.split("/")[2] if path else "s3-001"
    return rule_form("Edit access rules", scenario,
                     "Choose which folders staff and the nightly batch job can use. Applying changes grades your draft.",
                     parts, draft, token, opened, common_styles, path=path)


def read_rules(fields):
    policy = {}
    expected = {f"{role}-{field}" for role in ROLES for field in (*FIELDS, "count")}
    if set(fields) != expected:
        raise ValueError("Submit all choices from the access rule editor.")
    for role in ROLES:
        columns = [fields[f"{role}-{field}"] for field in FIELDS]
        count = len(columns[0]) - 1
        if fields[f"{role}-count"] != [str(count)] or count < 0 or any(len(col) != count + 1 for col in columns):
            raise ValueError(f"Reopen the {role} rules and submit all rows.")
        rules = []
        for index, values in enumerate(zip(*columns)):
            rule = dict(zip(FIELDS, values))
            if rule["effect"] == ("" if index == count else "remove"):
                continue
            rules.append(rule)
        policy[role] = rules
    validate(policy)
    return policy
