"""Edit actions and assignments for the policies in an IAM rehearsal draft."""

from html import escape

from iam_duties import DUTIES, ROLES, validate
from lab_json import decode_json
from rule_form import retained_choices, rule_form


def checkbox(field, value, label, checked):
    selected = " checked" if checked else ""
    return (f'<label class="choice-check"><input type="checkbox" name="{field}" '
            f'value="{value}"{selected}> {escape(label)}</label>')


def editor_page(draft, token, opened, common_styles, *, path=None):
    settings = decode_json(draft, "settings.json")
    validate(settings)
    policies = settings["policies"]
    rows = [f'<textarea hidden name="settings">\n{escape(draft)}</textarea>', '<h2>Policy actions</h2>']
    if not policies:
        rows.append('<p>This draft has no policies. Add one in the JSON editor to assign its actions.</p>')
    for i, (name, actions) in enumerate(policies.items()):
        rows.append(f'<fieldset class="rule-row"><legend>Actions in {escape(name)}</legend>')
        rows.extend(checkbox(f"actions-{i}", action, action, action in actions) for action in DUTIES)
        rows.append('</fieldset>')
    rows.append('<h2>Role assignments</h2>')
    for role in ROLES:
        assigned = set(settings["assignments"][role])
        rows.append(f'<fieldset class="rule-row"><legend>Policies for {role}</legend>')
        rows.extend(checkbox(role, str(i), name, name in assigned) for i, name in enumerate(policies))
        rows.append('</fieldset>')
    return rule_form("Edit IAM policies and assignments", "iam-001",
                     "Choose the actions in each policy and the policies attached to each role. "
                     "You can add or rename policies in the JSON editor.",
                     rows, draft, token, opened, common_styles, path=path)


def read_rules(fields):
    if len(fields.get("settings", [])) != 1:
        raise ValueError("Submit the original policy definitions with the IAM form.")
    settings = decode_json(fields["settings"][0], "settings.json")
    validate(settings)
    policies = settings["policies"]
    names = list(policies)
    allowed_fields = {"settings", *ROLES, *(f"actions-{i}" for i in range(len(names)))}
    if set(fields) - allowed_fields:
        raise ValueError("Reopen the IAM editor to submit its available policies.")

    def selection(field, choices):
        values = fields.get(field, [])
        if len(values) != len(set(values)) or any(value not in choices for value in values):
            raise ValueError(f"Choose each available value of {field} at most once.")
        return values

    for i, name in enumerate(names):
        policies[name] = retained_choices(policies[name], selection(f"actions-{i}", DUTIES), DUTIES)
    indexed = {str(i): name for i, name in enumerate(names)}
    for role in ROLES:
        chosen = [indexed[i] for i in selection(role, indexed)]
        settings["assignments"][role] = retained_choices(settings["assignments"][role], chosen, names)
    return settings
