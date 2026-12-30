"""Replay a local manifest queue and check the receipts created by its worker."""

import json
import re
from typing import NamedTuple

from grading import Check


EVENT_ID_FIELD = "delivery"
BUCKET = "cdl-harbor-manifests"
OWNER = "111122223333"
OTHER_OWNER = "444455556666"
KEY = "arrivals/monday.csv"


class Delivery(NamedTuple):
    identifier: str
    bucket: str
    owner: str
    key: str
    version: str


FIRST = Delivery("dock-701", BUCKET, OWNER, KEY, "rev-3")
RETRY = Delivery("dock-715", BUCKET, OWNER, KEY, "rev-3")
UPDATE = Delivery("dock-706", BUCKET, OWNER, KEY, "rev-4")
NEIGHBOR = Delivery("dock-720", "cdl-harbor-sandbox", OWNER, KEY, "sandbox-1")
LATER_OWNER = Delivery("dock-801", BUCKET, OTHER_OWNER, KEY, "other-1")


def validate(settings):
    if not isinstance(settings, dict) or set(settings) != {"publishers", "receipt_identity"}:
        raise ValueError("Provide publishers and receipt_identity.")
    if settings["receipt_identity"] not in ("delivery-id", "object-key", "object-version"):
        raise ValueError("Choose delivery-id, object-key or object-version for receipt_identity.")
    if not isinstance(settings["publishers"], list):
        raise ValueError("List the permitted bucket and owner pairs in publishers.")
    for number, rule in enumerate(settings["publishers"], 1):
        if not isinstance(rule, dict) or set(rule) != {"bucket", "owner"}:
            raise ValueError(f"Publisher {number} needs a bucket and an owner.")
        bucket, owner = rule["bucket"], rule["owner"]
        if not isinstance(bucket, str) or not re.fullmatch(r"\*|[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]", bucket):
            raise ValueError(f"Publisher {number}: use a literal bucket name or *.")
        if not isinstance(owner, str) or (owner != "*" and not re.fullmatch(r"[0-9]{12}", owner)):
            raise ValueError(f"Publisher {number}: use a 12-digit owner account or *.")


def accepts(publishers, delivery):
    return any(rule["bucket"] in ("*", delivery.bucket) and rule["owner"] in ("*", delivery.owner)
               for rule in publishers)


def run_queue(settings, deliveries):
    """Enqueue accepted deliveries, then drain them in observed arrival order."""
    queue = [d for d in deliveries if accepts(settings["publishers"], d)]
    receipts = []
    seen = set()
    for d in queue:
        identity = {"delivery-id": d.identifier, "object-key": (d.bucket, d.key),
                    "object-version": (d.bucket, d.key, d.version)}[settings["receipt_identity"]]
        if identity not in seen:
            seen.add(identity)
            receipts.append(d)
    return queue, receipts


def observations(settings):
    validate(settings)
    # The duplicate of rev-3 arrives after rev-4 has already reached the worker.
    current = [FIRST, UPDATE, RETRY, NEIGHBOR]
    queue, receipts = run_queue(settings, current)
    later_queue, later_receipts = run_queue(settings, [LATER_OWNER])
    rows = []
    for rehearsal, batch, accepted, recorded in (("current intake", current, queue, receipts),
                                                  ("later owner", [LATER_OWNER], later_queue, later_receipts)):
        for d in batch:
            disposition = "receipt created" if d in recorded else "repeat suppressed" if d in accepted else "not delivered"
            rows.append({"rehearsal": rehearsal, "delivery": d.identifier, "source_bucket": d.bucket,
                         "source_account": d.owner, "object_key": d.key, "version": d.version,
                         "queue": "accepted" if d in accepted else "blocked", "worker": disposition})
    return rows


def event_log(settings):
    return "".join(json.dumps(row, separators=(",", ":")) + "\n" for row in observations(settings))


def grade(settings):
    rows = {row["delivery"]: row for row in observations(settings)}

    def trace(delivery):
        row = rows[delivery.identifier]
        return (f"{delivery.identifier}: {delivery.bucket} ({delivery.owner}), {delivery.key} {delivery.version}. "
                f"Queue {row['queue']}. Worker outcome: {row['worker']}.")

    def worker_check(name, target, wanted, hint):
        return Check(name, wanted, rows[target.identifier]["worker"], hint, trace(target))

    def boundary_check(name, target, hint):
        return Check(name, "blocked", rows[target.identifier]["queue"], hint, trace(target))

    # Every supported publisher is a pair of exact values or wildcards. One
    # concrete non-approved pair per broad rule is enough to witness extra access.
    witness = None
    for rule in settings["publishers"]:
        bucket = "cdl-other-manifests" if rule["bucket"] == "*" else rule["bucket"]
        owner = OTHER_OWNER if rule["owner"] == "*" else rule["owner"]
        if (bucket, owner) != (BUCKET, OWNER):
            candidate = Delivery("scope-probe", bucket, owner, KEY, "probe-1")
            if run_queue(settings, [candidate])[0]:
                witness = candidate
                break
    return [
        worker_check("Intake records the first manifest", FIRST, "receipt created",
                     "Let the harbor bucket in the approved account publish to the intake queue."),
        worker_check("A newer version of the same key gets a receipt", UPDATE, "receipt created",
                     "Give each version its own identity even when the object key stays the same."),
        worker_check("The late duplicate creates no extra receipt", RETRY, "repeat suppressed",
                     "Use the original object version to recognize a repeat with a different delivery ID."),
        boundary_check("The neighboring bucket stays out of the queue", NEIGHBOR,
                       "Match the approved bucket as well as its owner in each publisher rule."),
        boundary_check("A later owner of the bucket name stays out", LATER_OWNER,
                       "Require the approved source account even when the bucket name matches."),
        Check("No additional publisher pairs are authorized", "limited", "extra publisher" if witness else "limited",
              "Each publisher rule should admit only the requested bucket and owner together.",
              (f"A separate probe from {witness.bucket} ({witness.owner}) reached the queue."
               if witness else "No configured rule admitted a bucket and account outside the requested pair.")),
    ]
