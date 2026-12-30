"""Grade prefix-based expiration eligibility for four local object families."""

import json
from datetime import datetime, time, timezone
from pathlib import Path

from grading import Check, Operation
from lab_json import read_json
from retention_rules import decision_for_key, enabled_rules, first_match, trace_expiration


def eligible(rule, day):
    return rule is not None and (day is None or rule.days <= day)


def evidence_for(key, rule):
    if rule is None:
        return f"{key!r} has no enabled expiration rule."
    return f"{key!r} first becomes eligible on day {rule.days} under {rule.name!r}."


def family_check(rules, name, prefix, example, day, expected, hint):
    # A rule can cover the whole family or a narrower prefix inside it.
    # The family's own key witnesses the broadest coverage. A nested rule's
    # prefix is itself a key that witnesses its narrower coverage.
    whole = first_match(rules, prefix)
    earliest = next((r for r in rules if prefix.startswith(r.prefix) or r.prefix.startswith(prefix)), None)
    any_due = eligible(earliest, day)
    all_due = eligible(whole, day)
    if all_due:
        observed = "all eligible"
    elif any_due:
        observed = "some eligible"
    else:
        observed = "all retained"

    # Prefer the example file when it has the same policy as the prefix key.
    whole_key = example if first_match(rules, example) == whole else prefix
    details = [evidence_for(whole_key, whole)]
    if earliest != whole:
        nested = earliest.prefix
        details.append(evidence_for(nested, earliest))
    when = "over the full retention period" if day is None else f"on day {day}"
    operation = Operation("Lifecycle review", f"Evaluate eligibility {when}", prefix)
    return Check(name, expected, observed, hint, " ".join(details), operation)


def grade(settings):
    rules = enabled_rules(settings)
    retained, due = "all retained", "all eligible"
    return [
        family_check(rules, "Keep investigation evidence", "evidence/", "evidence/ticket-17.json", None, retained,
                     "Inspect enabled rules that reach any part of the evidence prefix."),
        family_check(rules, "Keep temporary exports through day 6", "exports/tmp/", "exports/tmp/pack-17.csv", 6, retained,
                     "Find the earliest rule for the temporary export shown in the evidence."),
        family_check(rules, "Queue every temporary export on day 7", "exports/tmp/", "exports/tmp/pack-17.csv", 7, due,
                     "Check whether the seven-day rule covers every temporary export."),
        family_check(rules, "Keep receipts through day 29", "receipts/", "receipts/run-17.json", 29, retained,
                     "Look for a rule that expires a receipt before the review window ends."),
        family_check(rules, "Queue every receipt on day 30", "receipts/", "receipts/run-17.json", 30, due,
                     "Check the day count and the prefix of the receipt rule."),
        family_check(rules, "Keep signed exports", "exports/final/", "exports/final/order-17.csv", None, retained,
                     "Check whether a rule for temporary exports also covers the signed copies."),
    ]


EVENT_ID_FIELD = "eventID"


def utc_time(value):
    if not isinstance(value, str):
        raise ValueError("Give each sweep a creation time and a check time with a UTC offset.")
    try:
        timestamp = value[:-1] + "+00:00" if value.endswith("Z") else value
        instant = datetime.fromisoformat(timestamp)
    except ValueError as exc:
        raise ValueError("Use an ISO timestamp with a UTC offset for each sweep.") from exc
    if instant.utcoffset() is None:
        raise ValueError("Add a UTC offset to each sweep timestamp.")
    return instant.astimezone(timezone.utc)


def event_log(settings):
    rules = enabled_rules(settings)
    sweeps = read_json(Path(__file__).with_name("sweeps.json"))
    if not isinstance(sweeps, list) or not sweeps:
        raise ValueError("Provide at least one dispatch sweep in sweeps.json.")
    lines = []
    seen = set()
    for row in sweeps:
        if not isinstance(row, dict) or set(row) != {"id", "key", "created", "checked"}:
            raise ValueError("Give each sweep an id, key, created timestamp and checked timestamp.")
        event_id, key = row["id"], row["key"]
        if not isinstance(event_id, str) or not event_id.strip() or event_id in seen:
            raise ValueError("Give each sweep a distinct, nonempty id.")
        if not isinstance(key, str) or not key:
            raise ValueError("Give the sweep a nonempty object key.")
        seen.add(event_id)
        created, checked = utc_time(row["created"]), utc_time(row["checked"])
        if checked < created:
            raise ValueError(f"Sweep {event_id!r} precedes creation of its object.")
        # The first UTC midnight at or after creation is the zero-day boundary.
        days = (checked.date() - created.date()).days
        if created.time() != time.min:
            days -= 1
        days = max(0, days)
        event = {"eventID": event_id, "eventName": "Review expiration",
                 "createdUtc": created.isoformat(), "checkedUtc": checked.isoformat(),
                 **decision_for_key(rules, key, days)}
        lines.append(json.dumps(event, ensure_ascii=False))
    return "\n".join(lines)
