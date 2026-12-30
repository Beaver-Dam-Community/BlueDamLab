"""Replay an audit collection policy against fictional control and data events."""

import json
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from grading import Check
from lab_json import read_json


EVENT_ID_FIELD = "eventID"
S3 = "arn:aws:s3:::"
CLAIMS = S3 + "cdl-claims-desk/claims/"
PROBES = (
    ("trail-change", "Trail configuration change", "CreateTrail", "arn:aws:cloudtrail:", "recorded",
     "Keep management writes in the collection policy."),
    ("claim-read", "Read of a claims file", "GetObject", CLAIMS, "recorded",
     "Include object reads throughout the claims folder."),
    ("claim-write", "Write of a claims file", "PutObject", CLAIMS, "recorded",
     "The review also needs changes to claims files."),
    ("archive-read", "Read from the neighboring archive", "GetObject", S3 + "cdl-claims-desk/claims-archive/", "skipped",
     "Include the slash that separates claims from claims-archive."),
    ("other-write", "Write in the sandbox bucket", "PutObject", S3 + "cdl-claims-sandbox/claims/", "skipped",
     "Include the production bucket name in the object prefix."),
)


def validate(settings):
    if not isinstance(settings, dict) or set(settings) != {"management_writes", "object_activity", "object_arn_prefixes"}:
        raise ValueError("Provide management_writes, object_activity and object_arn_prefixes.")
    if not isinstance(settings["management_writes"], bool):
        raise ValueError("Use true or false for management_writes.")
    activity = settings["object_activity"]
    if not isinstance(activity, list) or any(item not in ("read", "write") for item in activity):
        raise ValueError("List read, write or both in object_activity.")
    prefixes = settings["object_arn_prefixes"]
    if not isinstance(prefixes, list) or any(
        not isinstance(p, str) or not p.startswith(S3) or "*" in p or not p.isprintable() for p in prefixes
    ):
        raise ValueError("List literal S3 ARN prefixes in object_arn_prefixes. Use a prefix without wildcards.")


def select(settings, event):
    if event["eventCategory"] == "Management":
        enabled = settings["management_writes"]
        return enabled, "Management write collection is on." if enabled else "Management write collection is off."
    activity = "read" if event["readOnly"] else "write"
    if activity not in settings["object_activity"]:
        return False, f"Object {activity} collection is off."
    matching = sorted({p for p in settings["object_arn_prefixes"] if event["resourceARN"].startswith(p)})
    if not matching:
        return False, "No configured ARN prefix matched."
    return True, "Matching ARN prefixes: " + ", ".join(matching) + "."


def collect(settings, journal):
    validate(settings)
    try:
        records = read_json(Path(__file__).with_name("events.json"))
        if not isinstance(records, dict):
            raise ValueError("The audit fixture must map each sample name to its event.")
    except (OSError, ValueError) as exc:
        journal.touch(exist_ok=False)
        return {}, {probe[0]: f"Cannot replay events.json. {exc}" for probe in PROBES}
    identifiers = Counter(record["eventID"] for record in records.values()
                          if isinstance(record, dict) and isinstance(record.get("eventID"), str))
    available = {}
    issues = {}
    for key, _, operation, prefix, _, _ in PROBES:
        event = records.get(key)
        category = "Management" if operation == "CreateTrail" else "Data"
        read_only = operation == "GetObject"
        if (not isinstance(event, dict) or event.get("eventCategory") != category
                or event.get("eventName") != operation or event.get("readOnly") is not read_only
                or not isinstance(event.get("resourceARN"), str) or not event["resourceARN"].startswith(prefix)
                or len(event["resourceARN"]) == len(prefix)
                or not isinstance(event.get("eventID"), str) or not event["eventID"].strip()
                or identifiers[event["eventID"]] != 1):
            issues[key] = f"events.json, {key}: missing or inconsistent evidence for {operation}."
            continue
        selected, reason = select(settings, event)
        available[key] = event, selected, reason
    with journal.open("x", encoding="utf-8", newline="\n") as stream:
        for event, selected, _ in available.values():
            if selected:
                stream.write(json.dumps(event, separators=(",", ":")) + "\n")
    return available, issues


def event_log(settings):
    with TemporaryDirectory(prefix="cloud-defense-trail-") as temporary:
        journal = Path(temporary) / "audit.jsonl"
        _, issues = collect(settings, journal)
        if issues:
            raise ValueError("Cannot export the complete replay. " + " ".join(issues.values()))
        return journal.read_text(encoding="utf-8")


def read_journal(journal, available):
    expected_ids = {event["eventID"] for event, _, _ in available.values()}
    written = {}
    with journal.open(encoding="utf-8") as stream:
        for number, line in enumerate(stream, 1):
            record = json.loads(line)
            identifier = record.get("eventID") if isinstance(record, dict) else None
            if not isinstance(identifier, str) or identifier not in expected_ids or identifier in written:
                raise ValueError(f"Unexpected or repeated event ID on audit log line {number}.")
            written[identifier] = record
    return written


def grade(settings):
    with TemporaryDirectory(prefix="cloud-defense-trail-") as temporary:
        journal = Path(temporary) / "audit.jsonl"
        available, issues = collect(settings, journal)
        try:
            written = read_journal(journal, available)
        except (OSError, ValueError) as exc:
            written = {}
            issues.update({key: f"Cannot verify the saved audit log. {exc}" for key in available})
    checks = []
    for key, name, operation, _, expected, hint in PROBES:
        if key in issues:
            checks.append(Check(name, expected, None, "Check the audit sample and local output, then grade again.", issues[key]))
            continue
        event, selected, reason = available[key]
        captured = written.get(event["eventID"])
        if (captured is not None) != selected or (selected and captured != event):
            checks.append(Check(name, expected, None, "Check the local audit output and grade again.",
                                f"{event['eventID']}: the saved record differs from the collector's decision."))
            continue
        observed = "recorded" if captured is not None else "skipped"
        evidence = (f"{event['eventID']} | {event['eventCategory']} | {operation} | {event['resourceARN']} | "
                    f"{observed} in audit.jsonl. {reason}")
        checks.append(Check(name, expected, observed, hint, evidence))

    prefixes = settings["object_arn_prefixes"]
    covers_folder = any(CLAIMS.startswith(p) for p in prefixes)
    outside = sorted({p for p in prefixes if not p.startswith(CLAIMS)})
    scope = "entire claims folder only"
    if outside:
        scope = "includes other locations"
    elif not covers_folder:
        scope = "missing part of the claims folder"
    evidence = (f"Required prefix: {CLAIMS}. Whole folder covered: {covers_folder}. "
                f"Prefixes extending outside it: {', '.join(outside) or 'none'}.")
    checks.append(Check("Scope for future object keys", "entire claims folder only", scope,
                        "Cover all future keys under claims/ and keep every configured prefix inside that folder.",
                        evidence))
    return checks
