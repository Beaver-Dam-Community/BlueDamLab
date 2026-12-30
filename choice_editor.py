"""Render scenario-defined choices and return the learner's settings as ordinary JSON."""

import re
from html import escape

from lab_json import decode_json, read_json
from rule_form import retained_choices, rule_form


def has_text(value):
    return isinstance(value, str) and bool(value.strip())


class ChoiceEditor:
    def __init__(self, scenario, description):
        if (not isinstance(description, dict) or set(description) != {"title", "introduction", "fields"}
                or not all(has_text(description[key]) for key in ("title", "introduction"))):
            raise ValueError("Provide a title, introduction and fields in settings-form.json.")
        fields = description["fields"]
        if not isinstance(fields, dict) or not fields:
            raise ValueError("Provide at least one field in settings-form.json.")
        for key, field in fields.items():
            if (not re.fullmatch(r"[a-z][a-z0-9_]*", key) or not isinstance(field, dict)
                    or set(field) not in ({"label", "type", "choices"}, {"label", "type", "choices", "default"})
                    or not has_text(field["label"])
                    or field["type"] not in ("single", "multiple")):
                raise ValueError(f"Give {key!r} a label, a single or multiple type, and choices in settings-form.json.")
            choices = field["choices"]
            if not isinstance(choices, dict) or not choices or not all(
                has_text(value) and has_text(label) for value, label in choices.items()
            ):
                raise ValueError(f"Map each permitted value of {key!r} to a label in settings-form.json.")
            if "default" in field and (field["type"] != "single" or not has_text(field["default"])
                                       or field["default"] not in choices):
                raise ValueError(f"The default for {key!r} must be a listed single-choice value.")
        self.scenario = scenario
        self.title = description["title"]
        self.introduction = description["introduction"]
        self.fields = fields
        self.required = {key for key, field in fields.items() if "default" not in field}

    def validate(self, settings):
        if not isinstance(settings, dict) or not self.required <= settings.keys() <= self.fields.keys():
            raise ValueError("Use the listed fields: " + ", ".join(self.fields)
                             + ". Required fields: " + (", ".join(sorted(self.required)) or "none") + ".")
        for key in settings:
            field = self.fields[key]
            values = settings[key] if field["type"] == "multiple" else [settings[key]]
            if not isinstance(values, list) or any(not isinstance(v, str) or v not in field["choices"] for v in values):
                raise ValueError(f"Choose a supported value for {key}.")

    def editor_page(self, draft, token, opened, common_styles, *, path=None):
        settings = decode_json(draft, "settings.json")
        self.validate(settings)
        rows = [f'<input type="hidden" name="settings" value="{escape(draft)}">']
        for key, field in self.fields.items():
            name, label = "choice-" + key, escape(field["label"])
            multiple = field["type"] == "multiple"
            kind = "checkbox" if multiple else "radio"
            selected = settings[key] if multiple else [settings.get(key, field.get("default"))]
            rows.append(f'<fieldset class="rule-row"><legend>{label}</legend>')
            for value, text in field["choices"].items():
                checked = " checked" if value in selected else ""
                rows.append(f'<label class="choice-check"><input type="{kind}" name="{name}" '
                            f'value="{escape(value)}"{checked}> {escape(text)}</label>')
            rows.append("</fieldset>")
        return rule_form(self.title, self.scenario, self.introduction, rows, draft, token, opened, common_styles, path=path)

    def read_rules(self, fields):
        expected = {"choice-" + key for key in self.fields} | {"settings"}
        if len(fields.get("settings", [])) != 1 or set(fields) - expected:
            raise ValueError("Reopen the settings form and submit the available choices.")
        original = decode_json(fields["settings"][0], "settings.json")
        self.validate(original)
        result = dict(original)
        for key, field in self.fields.items():
            values = fields.get("choice-" + key, [])
            if any(value not in field["choices"] for value in values) or len(values) != len(set(values)):
                raise ValueError(f"Choose each supported value of {key} at most once.")
            if field["type"] == "single":
                if len(values) != 1:
                    raise ValueError(f"Choose one value for {key}.")
                if key in original or values[0] != field.get("default"):
                    result[key] = values[0]
            else:
                # Keep order and repeated entries from an existing draft when the learner keeps that choice.
                result[key] = retained_choices(original[key], values, field["choices"])
        return result


def settings_form(folder):
    path = folder / "settings-form.json"
    return ChoiceEditor(folder.name, read_json(path)) if path.is_file() else None
