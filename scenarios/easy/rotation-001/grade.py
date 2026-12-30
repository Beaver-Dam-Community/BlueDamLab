"""Rehearse a credential handover against two synthetic local ledgers."""

import json

from grading import Check


EVENT_ID_FIELD = "eventName"
LEDGERS = {"orders": b"orders-verified-17", "training": b"training-record-42"}
EXPECTED = LEDGERS["orders"]


def read(bindings, version):
    return LEDGERS.get(bindings.get(version))


def rehearse(settings, candidate_target):
    bindings = {"v1": "orders"}
    if candidate_target is not None:
        bindings["v2"] = candidate_target
    current = "v1"
    if settings["retire_previous"] == "before-check":
        del bindings["v1"]

    gate = settings["promote_when"]
    candidate_read = read(bindings, "v2") if gate != "created" else None
    promoted = (gate == "created" or (gate == "any-read" and candidate_read is not None)
                or (gate == "expected-read" and candidate_read == EXPECTED))
    if promoted:
        current = "v2"
        if settings["retire_previous"] == "after-promotion":
            bindings.pop("v1", None)

    cached = "v1"
    first_read = read(bindings, cached)
    worker_read = first_read
    refreshed = first_read is None and settings["worker_refresh"] == "on-denial"
    if refreshed:
        cached = current
        worker_read = read(bindings, cached)
    probe = "not tested" if gate == "created" else describe(candidate_read)
    return {"current": current, "fresh": read(bindings, current), "cached": cached, "worker": worker_read,
            "previous": read(bindings, "v1"), "probe": probe, "first_read": first_read, "refreshed": refreshed}


def describe(result):
    return "no record" if result is None else result.decode("ascii")


def validate(settings):
    choices = {"promote_when": ("created", "any-read", "expected-read"),
               "retire_previous": ("before-check", "after-promotion", "keep"),
               "worker_refresh": ("never", "on-denial")}
    if not isinstance(settings, dict) or set(settings) != set(choices):
        raise ValueError("Provide promote_when, retire_previous and worker_refresh.")
    for field, options in choices.items():
        if settings[field] not in options:
            raise ValueError(f"For {field}, choose one of {', '.join(options)}.")


def event_log(settings):
    validate(settings)
    rows = []
    for label, target in (("Ready for orders", "orders"), ("Unregistered candidate", None),
                          ("Candidate bound to training", "training")):
        run = rehearse(settings, target)
        row = {"eventName": label, "candidate_probe": run["probe"], "current_version": run["current"],
               "fresh_worker": {"version": run["current"], "read": describe(run["fresh"])},
               "cached_worker": {"initial_version": "v1", "initial_read": describe(run["first_read"]),
                                 "refreshed": run["refreshed"], "final_version": run["cached"],
                                 "final_read": describe(run["worker"])},
               "previous_version_read": describe(run["previous"])}
        rows.append(json.dumps(row) + "\n")
    return "".join(rows)


def grade(settings):
    validate(settings)
    ready = rehearse(settings, "orders")
    missing = rehearse(settings, None)
    neighbor = rehearse(settings, "training")

    def handover_check(name, run):
        observed = "v1 serves orders" if run["current"] == "v1" and run["fresh"] == EXPECTED else "handover failed"
        return Check(name, "v1 serves orders", observed,
                     "Read the intended ledger with the candidate before promoting it or retiring v1.",
                     f"Candidate probe: {run['probe']}. Current: {run['current']}. Fresh read: {describe(run['fresh'])}.")

    return [
        Check("A new worker uses the ready candidate", "v2 serves orders",
              "v2 serves orders" if ready["current"] == "v2" and ready["fresh"] == EXPECTED else "handover failed",
              "Promote the candidate once it can read the orders ledger.",
              f"Current: {ready['current']}. Fresh read: {describe(ready['fresh'])}."),
        Check("The ready candidate is tested before promotion", "orders-verified-17", ready["probe"],
              "Test the pending version against the expected ledger record.",
              f"Candidate probe before the handover: {ready['probe']}."),
        Check("A running worker refreshes its cached version", "v2 serves orders",
              f"{ready['cached']} serves orders" if ready["worker"] == EXPECTED else "read failed",
              "Retire the old binding after promotion and let the worker refresh following a denial.",
              f"Worker started with v1, finished with {ready['cached']}, and read {describe(ready['worker'])}."),
        Check("The retired version can no longer read", "no record", describe(ready["previous"]),
              "Remove the old service binding after the successful handover.",
              f"After handover a direct v1 read returned {describe(ready['previous'])}."),
        handover_check("An unregistered candidate leaves the service available", missing),
        handover_check("A candidate for the wrong ledger leaves the service available", neighbor),
    ]
