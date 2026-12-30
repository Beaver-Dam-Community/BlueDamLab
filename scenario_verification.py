"""Check a contributor's scenario against its starter and declared examples."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from choice_editor import settings_form
from grading import GraderError, build_report
from lab_json import read_json
from practice_hints import load_hints
from predictions import prediction_prompts, verify_predictions
from scenario_inputs import practice_inputs
from scenario_runtime import call_scenario, event_export, event_rows, index_events, load_grader


def verify_form_defaults(folder, form, settings, checks, evaluate):
    expected = {c.name: (c.expected, c.observed, c.operation) for c in checks}
    for key, field in form.fields.items():
        if "default" not in field or settings.get(key, field["default"]) != field["default"]:
            continue
        alternative = dict(settings)
        if key in settings:
            del alternative[key]
        else:
            alternative[key] = field["default"]
        with TemporaryDirectory(prefix="cloud-defense-default-") as directory:
            path = Path(directory) / "settings.json"
            path.write_text(json.dumps(alternative), encoding="utf-8")
            observed = {c.name: (c.expected, c.observed, c.operation) for c in evaluate(folder, path)}
        for name in sorted(expected.keys() | observed.keys()):
            if expected.get(name) != observed.get(name):
                raise ValueError(f"The default for {key!r} changes {name!r} when the field is omitted.")


def verify_practice_formats(folder, export, choices, path, checks, evaluate):
    if choices is not None:
        try:
            settings = read_json(path)
            choices.validate(settings)
            verify_form_defaults(folder, choices, settings, checks, evaluate)
        except (OSError, ValueError) as exc:
            raise ValueError(f"settings-form.json for {path.name}: {exc}") from exc
    render, field = export
    if render is not None:
        try:
            rows = event_rows(call_scenario(folder, render, read_json(path)))
            if field is not None:
                index_events(rows, field)
        except (OSError, ValueError) as exc:
            raise ValueError(f"event_log for {path.name}: {exc}") from exc


def verify_example(folder, case, path, starter, evaluate, verify_outputs):
    if not isinstance(case, dict) or set(case) not in ({"settings", "checks"}, {"settings", "error_contains"}):
        raise ValueError("Provide settings and either checks or error_contains.")
    path.write_text(json.dumps(case["settings"]), encoding="utf-8")
    if "error_contains" in case:
        fragment = case["error_contains"]
        if not isinstance(fragment, str) or not fragment.strip():
            raise ValueError("Provide a nonempty expected error message.")
        try:
            evaluate(folder, path)
        except GraderError:
            raise
        except ValueError as exc:
            if fragment in str(exc):
                return False
            raise ValueError(f"Expected an error containing {fragment!r}. Received {str(exc)!r}.") from exc
        raise ValueError(f"Expected an error containing {fragment!r}. The settings were accepted.")
    expected = case["checks"]
    if not isinstance(expected, dict) or any(v not in ("passed", "failed", "error") for v in expected.values()):
        raise ValueError("Map check names to passed, failed or error.")
    checks = evaluate(folder, path)
    report = build_report(folder.name, checks, starter)
    actual = {row["name"]: row["status"] for row in report["checks"]}
    for name in sorted(actual.keys() | expected.keys()):
        if actual.get(name) != expected.get(name):
            raise ValueError(f"{name!r}: expected {expected.get(name, 'undeclared')}, "
                             f"observed {actual.get(name, 'missing')}.")
    verify_outputs(path, checks)
    return report["status"] == "passed"


def verify_scenario(folder, evaluate):
    for name in ("grade.py", "starter.json", "README.md", "explanation.md"):
        if not (folder / name).is_file():
            raise ValueError(f"Missing required scenario file: {name}")
    for name in ("README.md", "explanation.md"):
        with (folder / name).open(encoding="utf-8-sig") as doc:
            first = doc.readline().strip()
            if not first.startswith("# ") or not first[2:].strip():
                raise ValueError(f"Give {name} a title on its first line.")
    starter = evaluate(folder, folder / "starter.json")
    load_hints(folder, {check.name: check.expected for check in starter})
    if any(check.status == "error" for check in starter) or all(check.passed for check in starter):
        raise ValueError("The starter needs measurable results and at least one unmet requirement.")
    export = event_export(load_grader(folder))
    choices = settings_form(folder)
    prompts = prediction_prompts(folder)

    def verify_outputs(path, checks):
        verify_predictions(prompts, checks)
        if all(check.observed is not None for check in checks):
            verify_practice_formats(folder, export, choices, path, checks, evaluate)

    verify_outputs(folder / "starter.json", starter)
    for sample in practice_inputs(folder):
        try:
            checks = evaluate(folder, sample.path)
            report = build_report(folder.name, checks, starter)
            if report["summary"]["unavailable"]:
                raise ValueError("The sample needs a measurable result for every check.")
            verify_outputs(sample.path, checks)
        except ValueError as exc:
            raise ValueError(f"practice-inputs.json, {sample.filename}: {exc}") from exc
    manifest = folder / "cases.json"
    if not manifest.exists():
        return len(starter), 0
    cases = read_json(manifest)
    if not isinstance(cases, dict) or not cases:
        raise ValueError("Provide at least one named example in cases.json.")
    with TemporaryDirectory(prefix="cloud-defense-verify-") as temporary:
        path = Path(temporary) / "settings.json"
        solved = False
        for name, case in cases.items():
            if not name.strip():
                raise ValueError("Give each example in cases.json a descriptive name.")
            try:
                passed = verify_example(folder, case, path, starter, evaluate, verify_outputs)
                solved = solved or passed
            except ValueError as exc:
                raise ValueError(f"cases.json, {name!r}: {exc}") from exc
        if not solved:
            raise ValueError("Include a case in cases.json whose settings pass every requirement.")
    return len(starter), len(cases)
