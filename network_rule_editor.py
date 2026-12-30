"""Edit the fictional storefront's inbound TCP rules using local HTML forms."""

import re
from html import escape

from lab_json import decode_json
from network_rules import group_rules, simple_rules, trace_connection
from rule_form import InvalidRule, rule_form


def connection_form(draft, path, connection):
    client, port = connection if connection else ("10.24.8.10", "22")
    opened = " open" if connection else ""
    parts = [f'<details class="guide"{opened}><summary>Trace a connection</summary>',
             '<p>Check one client against the inbound rules in the settings box.</p>',
             '<div class="rule-fields">',
             input_box("client-ipv4", "Client IPv4 address", client),
             input_box("tcp-port", "Destination TCP port", port),
             '</div><button class="secondary" type="submit" name="action" value="trace" '
             f'formaction="{path}#connection-result">Check connection</button>']
    if connection:
        try:
            trace = trace_connection(decode_json(draft, "settings.json"), client.strip(), port.strip())
        except ValueError as exc:
            parts.append(f'<p id="connection-result" tabindex="-1" role="alert">{escape(str(exc))}</p>')
        else:
            parts.extend([f'<h3 id="connection-result" tabindex="-1">Connection {trace["decision"]}</h3>',
                          f'<p>Client {trace["client_ipv4"]} · TCP {trace["tcp_port"]}</p>'])
            if trace["matching_rules"]:
                parts.append('<ul>')
                for row in trace["matching_rules"]:
                    ports = str(row["first_port"]) if row["first_port"] == row["last_port"] else (
                        f'{row["first_port"]}–{row["last_port"]}')
                    parts.append(f'<li>{escape(row["rule"])} · TCP {ports} · {row["source"]}</li>')
                parts.append('</ul>')
            else:
                parts.append('<p>No inbound rule matches this client and port.</p>')
    return "".join([*parts, '</details>'])


def original_settings(draft):
    settings = decode_json(draft, "settings.json")
    if isinstance(settings, dict) and "SecurityGroups" in settings:
        list(group_rules(settings))
    else:
        list(simple_rules(settings))
    return settings


def input_box(name, label, value):
    return (f'<label>{label}<input name="{name}" value="{escape(str(value))}" '
            'type="text" spellcheck="false"></label>')


def editor_page(draft, token, opened, common_styles, *, submitted=None, error=None, path=None):
    settings = original_settings(draft)
    submitted = submitted or {}

    def value(key, default=""):
        return submitted.get(key, [default])[0]

    def keep_rule(key):
        selected = " selected" if value(key) == "remove" else ""
        return (f'<label>Rule action<select name="{key}"><option value="keep">Keep rule</option>'
                f'<option value="remove"{selected}>Remove rule</option></select></label>')

    def add_row(key, native):
        fields = [input_box(key + "-port", "First TCP port" if native else "TCP port", value(key + "-port"))]
        if native:
            fields.append(input_box(key + "-last", "Last TCP port (optional)", value(key + "-last")))
        fields.append(input_box(key + "-source", "IPv4 source (CIDR)", value(key + "-source")))
        return ('<fieldset class="rule-row"><legend>Add a rule</legend><div class="rule-fields">'
                + "".join(fields) + '</div></fieldset>')

    parts = [f'<input type="hidden" name="settings" value="{escape(draft)}">']
    if "inbound" in settings:
        parts.append('<section aria-labelledby="inbound"><h2 id="inbound">Inbound TCP rules</h2>')
        for number, rule in enumerate(settings["inbound"], 1):
            key = f"rule-{number}"
            parts.extend([f'<fieldset class="rule-row"><legend>Rule {number}</legend><div class="rule-fields">',
                          input_box(key + "-port", "TCP port", value(key + "-port", rule["port"])),
                          input_box(key + "-source", "IPv4 source (CIDR)", value(key + "-source", rule["source"])),
                          keep_rule(key), '</div></fieldset>'])
        parts.extend([add_row("new", False), '</section>'])
        intro = "Change the port or source for each rule. Leave the new row empty to keep the current rule count."
    else:
        intro = "Review permissions in both attached groups. Remove an old permission or add its narrower replacement."
        for group in settings["SecurityGroups"]:
            key = group["GroupId"]
            parts.append(f'<section aria-labelledby="{key}"><h2 id="{key}">{key}</h2>')
            if not group["IpPermissions"]:
                parts.append('<p>This group has no inbound permissions.</p>')
            for number, rule in enumerate(group["IpPermissions"], 1):
                ports = ("All protocols" if rule["IpProtocol"] == "-1" else
                         f'TCP {rule["FromPort"]}' if rule["FromPort"] == rule["ToPort"] else
                         f'TCP {rule["FromPort"]}–{rule["ToPort"]}')
                parts.append(f'<fieldset class="rule-row"><legend>Rule {number}</legend><p>{ports}</p><ul>')
                for source in rule["IpRanges"]:
                    note = source.get("Description")
                    parts.append(f'<li>{escape(source["CidrIp"])}' + (f' · {escape(note)}' if note else "") + '</li>')
                parts.extend(['</ul><div class="rule-fields">', keep_rule(f"{key}-{number}"), '</div></fieldset>'])
            parts.extend([add_row(key + "-new", True), '</section>'])
    return rule_form("Edit inbound rules", "network-001", intro, parts, draft, token, opened, common_styles,
                     error=error, path=path)


def read_rules(fields):
    if "settings" not in fields or any(len(values) != 1 for values in fields.values()):
        raise ValueError("Submit one complete set of inbound rules.")
    values = {key: items[0] for key, items in fields.items()}
    settings = original_settings(values.pop("settings"))

    def port(raw):
        if not re.fullmatch(r"[0-9]{1,5}", raw):
            raise InvalidRule("Enter a whole TCP port number for each rule.")
        return int(raw)

    def keep(key):
        choice = values.pop(key)
        if choice not in ("keep", "remove"):
            raise ValueError("Select Keep rule or Remove rule.")
        return choice == "keep"

    def new_rule(key, native):
        first = values.pop(key + "-port").strip()
        last = values.pop(key + "-last").strip() if native else ""
        source = values.pop(key + "-source").strip()
        if not (first or last or source):
            return []
        if not first or not source:
            raise InvalidRule("To add a rule, enter both a TCP port and an IPv4 source.")
        if native:
            return [{"IpProtocol": "tcp", "FromPort": port(first), "ToPort": port(last or first),
                     "IpRanges": [{"CidrIp": source}]}]
        return [{"port": port(first), "source": source}]

    try:
        if "inbound" in settings:
            rules = []
            for number in range(1, len(settings["inbound"]) + 1):
                key = f"rule-{number}"
                raw, source = values.pop(key + "-port").strip(), values.pop(key + "-source").strip()
                if keep(key):
                    rules.append({"port": port(raw), "source": source})
            settings["inbound"] = rules + new_rule("new", False)
            validate = simple_rules
        else:
            for group in settings["SecurityGroups"]:
                key = group["GroupId"]
                retained = [row for n, row in enumerate(group["IpPermissions"], 1) if keep(f"{key}-{n}")]
                group["IpPermissions"] = retained + new_rule(key + "-new", True)
            validate = group_rules
    except KeyError as exc:
        raise ValueError("Reopen the inbound rules and submit all rows.") from exc
    if values:
        raise ValueError("Submit only the fields shown in the inbound rules form.")
    try:
        list(validate(settings))
    except ValueError as exc:
        raise InvalidRule(str(exc)) from exc
    return settings
