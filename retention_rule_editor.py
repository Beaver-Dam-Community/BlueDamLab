"""Edit the enabled state, prefix and day count of local expiration schedules."""

import json
import re
from html import escape

from lab_json import decode_json
from retention_rules import enabled_rules, trace_expiration
from rule_form import InvalidRule, rule_form


def object_form(draft, path, query):
    key, day = query if query is not None else ("receipts/pending/april-24.json", "30")
    opened = " open" if query is not None else ""
    parts = [f'<details class="guide"{opened}><summary>Trace an object</summary>',
             '<p>Check one key against the schedule currently in the settings box.</p><div class="rule-fields">',
             f'<label>Object key<input name="object-key" value="{escape(key)}"></label>',
             f'<label>Policy day<input name="policy-day" inputmode="numeric" value="{escape(day)}"></label></div>',
             f'<button type="submit" class="secondary" name="action" value="trace" '
             f'formaction="{path}#object-result">Check object</button>']
    if query is not None:
        try:
            trace = trace_expiration(decode_json(draft, "settings.json"), key, day)
        except ValueError as exc:
            parts.append(f'<p id="object-result" tabindex="-1" role="alert">{escape(str(exc))}</p>')
        else:
            parts.append(f'<h3 id="object-result" tabindex="-1">Object {trace["decision"]}</h3>')
            parts.append(f'<p><code>{escape(key)}</code> on policy day {trace["policyDay"]}.</p>')
            if trace["matchingRules"]:
                parts.append(f'<p>First eligible on policy day {trace["firstEligibleDay"]}.</p><ul>')
                for rule in trace["matchingRules"]:
                    prefix = f'<code>{escape(rule["prefix"])}</code>' if rule["prefix"] else 'every key'
                    parts.append(f'<li>{escape(rule["name"])} · {prefix} · day {rule["days"]}</li>')
                parts.append('</ul>')
            else:
                parts.append('<p>No enabled expiration rule matches this key.</p>')
    return "".join([*parts, '</details>'])


def quoted_prefix(prefix):
    return any(not char.isprintable() for char in prefix)


def editor_page(draft, token, opened, common_styles, *, path=None, submitted=None, error=None):
    settings = decode_json(draft, "settings.json")
    enabled_rules(settings)
    rows = [f'<textarea hidden name="settings">\n{escape(draft)}</textarea>']

    def value(field, initial):
        return submitted.get(field, [""])[0] if submitted is not None else initial

    def field(label, key, initial, *, numeric=False):
        mode = ' inputmode="numeric"' if numeric else ""
        return (f'<label>{label}<input name="{key}" value="{escape(value(key, initial))}"'
                f'{mode}></label>')

    def tick(label, key, initial=False):
        checked = ' checked' if value(key, "yes" if initial else "") == "yes" else ""
        return (f'<label class="choice-check"><input type="checkbox" name="{key}" '
                f'value="yes"{checked}> {label}</label>')

    for number, (name, rule) in enumerate(settings["rules"].items()):
        key = str(number)
        prefix = rule["prefix"]
        label = "Key prefix"
        if quoted_prefix(prefix):
            prefix = json.dumps(prefix, ensure_ascii=True)
            label = "Key prefix (JSON string)"
        rows.extend([f'<fieldset class="rule-row"><legend>{escape(name)}</legend><div class="rule-fields">',
                     field(label, key + "-prefix", prefix),
                     field("Days until eligible", key + "-days", str(rule["days"]), numeric=True), '</div>',
                     tick("Enabled", key + "-enabled", rule["enabled"]),
                     tick("Remove this schedule", key + "-remove"), '</fieldset>'])
    rows.extend(['<fieldset class="rule-row"><legend>Add a schedule</legend><div class="rule-fields">',
                 field("Schedule name", "new-name", ""), field("Key prefix", "new-prefix", ""),
                 field("Days until eligible", "new-days", "", numeric=True), '</div>',
                 tick("Enabled", "new-enabled", True), '</fieldset>'])
    return rule_form("Edit expiration schedules", "retention-001",
                     "An empty prefix reaches every key. Leave the new schedule fields empty to keep the current list.",
                     rows, draft, token, opened, common_styles, error=error, path=path)


def read_rules(fields):
    if "settings" not in fields or any(len(values) != 1 for values in fields.values()):
        raise ValueError("Submit one complete copy of the expiration schedule form.")
    values = {key: entries[0] for key, entries in fields.items()}
    settings = decode_json(values.pop("settings"), "settings.json")
    enabled_rules(settings)

    def checked(key):
        flag = values.pop(key, "")
        if flag not in ("", "yes"):
            raise ValueError("Reopen the schedule form and choose its checkboxes.")
        return flag == "yes"

    def rule(prefix, days, enabled):
        if not re.fullmatch("[0-9]+", days):
            raise InvalidRule("Enter a positive whole number of days for each schedule.")
        try:
            count = int(days)
        except ValueError as exc:
            raise InvalidRule("Enter a smaller whole number of days.") from exc
        if count < 1:
            raise InvalidRule("Enter a positive whole number of days for each schedule.")
        return {"enabled": enabled, "prefix": prefix, "days": count}

    updated = {}
    for number, (name, original) in enumerate(settings["rules"].items()):
        key = str(number)
        if key + "-prefix" not in values or key + "-days" not in values:
            raise ValueError("Reopen the schedule form before editing an existing row.")
        prefix = values.pop(key + "-prefix")
        days = values.pop(key + "-days")
        enabled = checked(key + "-enabled")
        if checked(key + "-remove"):
            continue
        if quoted_prefix(original["prefix"]):
            try:
                prefix = decode_json(prefix, "key prefix")
            except ValueError as exc:
                raise InvalidRule("Enter the quoted prefix as a JSON string.") from exc
            if not isinstance(prefix, str):
                raise InvalidRule("Enter the quoted prefix as a JSON string.")
        updated[name] = rule(prefix, days, enabled)

    name = values.pop("new-name", "")
    prefix = values.pop("new-prefix", "")
    days = values.pop("new-days", "")
    enabled = checked("new-enabled")
    if values:
        raise ValueError("Reopen the schedule editor to submit its available fields.")
    if name or prefix or days:
        if not name.strip():
            raise InvalidRule("Give the new schedule a name.")
        if name in updated:
            raise InvalidRule("Choose a different name for the new schedule.")
        updated[name] = rule(prefix, days, enabled)
    return {"rules": updated}
