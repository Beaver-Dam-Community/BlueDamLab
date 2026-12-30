"""Replay a fictional S3 audit excerpt against a local notification rule."""

import json
from pathlib import Path

from grading import Check
from lab_json import read_json


EVENT_ID_FIELD = "eventID"
BUCKET = "cdl-release-desk"
PREFIX = "catalog/"
OPERATIONS = ("PutObject", "DeleteObject", "GetObject")
REQUIREMENTS = {
    "Denied catalog uploads": (2, "notify all", "Include denied PutObject events throughout the catalog folder."),
    "Denied catalog deletions": (1, "notify all", "Include denied DeleteObject events throughout the catalog folder."),
    "Successful catalog changes": (2, "keep all quiet", "Successful publication belongs in the audit log only."),
    "Other S3 errors": (1, "keep all quiet", "Limit this queue to events with the AccessDenied error code."),
    "Catalog reads": (1, "keep all quiet", "The on-call request covers changes to objects."),
    "Neighboring keys": (1, "keep all quiet", "Include the slash that ends the catalog folder name."),
    "Other buckets": (1, "keep all quiet", "Match the release bucket as well as the object key."),
}


def validate(settings):
    if not isinstance(settings, dict) or set(settings) != {"bucket", "key_prefix", "operations", "result"}:
        raise ValueError("Provide bucket, key_prefix, operations and result.")
    if not isinstance(settings["bucket"], str) or not settings["bucket"].strip():
        raise ValueError("Enter a bucket name or * for bucket.")
    if not isinstance(settings["key_prefix"], str):
        raise ValueError("Enter a string for key_prefix. An empty string matches all keys.")
    operations = settings["operations"]
    if not isinstance(operations, list) or any(op not in OPERATIONS for op in operations):
        raise ValueError("List supported operations in an array: PutObject, DeleteObject or GetObject.")
    if settings["result"] not in ("any", "access-denied", "success"):
        raise ValueError("Choose any, access-denied or success for result.")


def read_events(path):
    excerpt = read_json(path)
    if not isinstance(excerpt, dict) or not isinstance(excerpt.get("Records"), list):
        raise ValueError("The audit excerpt needs a Records array.")
    events = {}
    for index, record in enumerate(excerpt["Records"], 1):
        if not isinstance(record, dict) or record.get("eventSource") != "s3.amazonaws.com":
            raise ValueError(f"Record {index} needs an S3 event source.")
        event_id = record.get("eventID")
        request = record.get("requestParameters")
        if not isinstance(request, dict) or not all(
            isinstance(value, str) and value.strip()
            for value in (event_id, request.get("bucketName"), request.get("key"))
        ):
            raise ValueError(f"Record {index} needs an event ID, bucket and object key.")
        if record.get("eventName") not in OPERATIONS or (
            "errorCode" in record and not (isinstance(record["errorCode"], str) and record["errorCode"].strip())
        ):
            raise ValueError(f"Check the operation and error code on record {index}.")
        if event_id in events and events[event_id] != record:
            raise ValueError(f"Conflicting records have the same event ID: {event_id}.")
        events[event_id] = record
    return events.values()


def requirement(record):
    request = record["requestParameters"]
    if request["bucketName"] != BUCKET:
        return "Other buckets"
    if not request["key"].startswith(PREFIX):
        return "Neighboring keys"
    if record["eventName"] == "GetObject":
        return "Catalog reads"
    if "errorCode" not in record:
        return "Successful catalog changes"
    if record["errorCode"] != "AccessDenied":
        return "Other S3 errors"
    return "Denied catalog uploads" if record["eventName"] == "PutObject" else "Denied catalog deletions"


def matches(settings, record):
    request = record["requestParameters"]
    error = record.get("errorCode")
    return (
        settings["bucket"] in ("*", request["bucketName"])
        and request["key"].startswith(settings["key_prefix"])
        and record["eventName"] in settings["operations"]
        and (settings["result"] == "any"
             or (settings["result"] == "access-denied" and error == "AccessDenied")
             or (settings["result"] == "success" and error is None))
    )


def decisions(settings):
    validate(settings)
    for record in read_events(Path(__file__).with_name("events.json")):
        yield record, requirement(record), matches(settings, record)


def event_log(settings):
    rows = []
    for record, group, notify in decisions(settings):
        row = {"eventID": record["eventID"], "eventName": record["eventName"],
               "requestParameters": record["requestParameters"], "result": record.get("errorCode", "success"),
               "review_group": group, "queue": "queued" if notify else "quiet"}
        if "eventTime" in record:
            row["eventTime"] = record["eventTime"]
        rows.append(json.dumps(row) + "\n")
    return "".join(rows)


def grade(settings):
    groups = {name: [] for name in REQUIREMENTS}
    for record, group, notify in decisions(settings):
        groups[group].append((record, notify))

    checks = []
    for name, (minimum_records, expected, hint) in REQUIREMENTS.items():
        samples = groups[name]
        if len(samples) < minimum_records:
            checks.append(Check(name, expected, None, "Restore the audit excerpt and grade again.",
                                f"Found {len(samples)} of {minimum_records} required source records."))
            continue
        queued = 0
        evidence = []
        for record, notify in samples:
            queued += int(notify)
            request = record["requestParameters"]
            evidence.append(
                f"{record['eventID']} | {record['eventName']} s3://{request['bucketName']}/{request['key']} "
                f"| {record.get('errorCode', 'success')} | {'queued' if notify else 'quiet'}"
            )
        observed = "keep all quiet"
        if queued:
            observed = "notify all" if queued == len(samples) else "mixed delivery"
        checks.append(Check(name, expected, observed, hint, "\n".join(evidence)))
    return checks
