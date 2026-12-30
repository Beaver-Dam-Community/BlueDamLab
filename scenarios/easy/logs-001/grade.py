"""Inspect the records emitted by a fictional cloud sign-in service."""

from grading import Check


MASK = "[REDACTED]"
ACTIONS = ("copy", "mask", "drop")
KNOWN_FIELDS = {"request_id", "operation", "result", "password", "session_token"}
EVENTS = (
    {"request_id": "req-081", "operation": "sign-in", "result": "denied", "password": "DEMO-PASSWORD-A"},
    {"request_id": "req-082", "operation": "sign-in", "result": "allowed", "password": "DEMO-PASSWORD-B",
     "session_token": "DEMO-SESSION", "client_context": {"contact": "sample@example.invalid"}},
    {"request_id": "req-081", "operation": "send-response", "result": "denied"},
)


def project(event, settings):
    entry = {}
    for field, value in event.items():
        action = settings["fields"].get(field, settings["default"])
        if action == "copy":
            entry[field] = value
        elif action == "mask":
            entry[field] = MASK
    return entry


def grade(settings):
    if not isinstance(settings, dict) or set(settings) != {"default", "fields"}:
        raise ValueError("Provide a default action and a fields object.")
    if settings["default"] not in ACTIONS:
        raise ValueError("Use copy, mask or drop for default.")
    fields = settings["fields"]
    if not isinstance(fields, dict) or fields.keys() - KNOWN_FIELDS:
        raise ValueError("Choose field overrides from request_id, operation, result, password and session_token.")
    if any(action not in ACTIONS for action in fields.values()):
        raise ValueError("Use copy, mask or drop for each field action.")

    emitted = [project(event, settings) for event in EVENTS]
    groups = {}
    for index, entry in enumerate(emitted, 1):
        groups.setdefault(entry.get("request_id"), []).append(index)
    linked = groups.get("req-081") == [1, 3] and groups.get("req-082") == [2]
    correlated = Check("Trace both requests independently", "linked", "linked" if linked else "trace lost",
                       "Keep the service's original request IDs so support can group each request's records.",
                       f"req-081 matched records {groups.get('req-081', [])}. "
                       f"req-082 matched records {groups.get('req-082', [])}.")
    intact = sum(all(entry.get(field) == source[field] for field in ("operation", "result"))
                 for entry, source in zip(emitted, EVENTS))
    outcomes = Check("Keep the operation and result on every record", "intact",
                     "intact" if intact == len(EVENTS) else "details lost",
                     "Support needs the original operation and outcome for each step.",
                     f"{intact} of {len(EVENTS)} emitted records retain the operation and result.")

    def privacy(name, field, hint):
        evidence = []
        exposed = False
        for index, (source, entry) in enumerate(zip(EVENTS, emitted), 1):
            if field not in source:
                continue
            if field not in entry:
                disposition = "omitted"
            elif entry[field] == MASK:
                disposition = "masked"
            else:
                disposition = "copied"
                exposed = True
            evidence.append(f"Record {index}: {field} {disposition}.")
        return Check(name, "protected", "exposed" if exposed else "protected", hint, "\n".join(evidence))

    return [
        correlated, outcomes,
        privacy("Protect passwords in the log", "password", "Omit passwords or replace them with a fixed mask."),
        privacy("Protect session tokens in the log", "session_token", "Review what is emitted for a successful sign-in."),
        privacy("Protect a newly introduced field", "client_context",
                "Apply a safe default to fields the service adds in a later release."),
    ]
