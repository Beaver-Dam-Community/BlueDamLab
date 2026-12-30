"""Load an exercise grader and report author errors consistently."""

import runpy
from pathlib import Path
from threading import RLock

from grading import GraderError
from lab_json import canonical, decode_json


_grader_load_lock = RLock()


def call_scenario(folder, function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except (OSError, ValueError):
        raise
    except (Exception, SystemExit) as exc:
        raise GraderError(
            f"The grader for {folder.name} could not run ({type(exc).__name__}: {exc}). "
            f"Check the scenario with python lab.py verify {folder.name}."
        ) from exc


def load_grader(folder: Path) -> dict:
    # run_path temporarily changes sys.argv and sys.modules even for plain files.
    # Concurrent browser requests can grade independently once the module is loaded.
    with _grader_load_lock:
        return call_scenario(folder, runpy.run_path, str(folder / "grade.py"))


def event_export(grader):
    render = grader.get("event_log")
    field = grader.get("EVENT_ID_FIELD")
    if render is not None and not callable(render):
        raise GraderError("Define event_log(settings) as a function or omit it.")
    if field is not None and (not isinstance(field, str) or not field.strip() or render is None):
        raise GraderError("EVENT_ID_FIELD needs a field name and an event_log function.")
    return render, field


def event_renderer(folder):
    render, _ = event_export(load_grader(folder))
    if render is None:
        raise ValueError("This scenario does not export an audit event log.")
    return render


def event_rows(text):
    if not isinstance(text, str):
        raise GraderError("The exercise must export the event log as JSON Lines text.")
    lines = text.removesuffix("\n").split("\n") if text else []
    rows = []
    for number, line in enumerate(lines, 1):
        try:
            event = decode_json(line, f"event log line {number}")
        except ValueError as exc:
            raise GraderError(str(exc)) from exc
        if not isinstance(event, dict):
            raise GraderError(f"Event log line {number} must contain a JSON object.")
        rows.append(event)
    return rows


def index_events(rows, field):
    indexed = {}
    for number, row in enumerate(rows, 1):
        value = row.get(field)
        if not isinstance(value, str) or not value.strip():
            raise GraderError(f"Event {number} needs a nonempty string in {field!r} for comparison.")
        if value in indexed:
            raise GraderError(f"More than one event has {field}={value!r}. Select a unique event identifier.")
        indexed[value] = row
    return indexed


def event_changes(earlier, current, field):
    if field is None:
        raise ValueError("This exercise does not declare an event identifier for comparison.")
    before, after = index_events(earlier, field), index_events(current, field)
    changes = []
    for value in sorted(before.keys() | after.keys()):
        old, new = before.get(value), after.get(value)
        if canonical(old) == canonical(new):
            continue
        change = "added" if old is None else "removed" if new is None else "changed"
        changes.append({"id": value, "change": change, "before": old, "after": new})
    return changes
