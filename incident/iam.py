"""IAM-001 case material and deterministic evidence, policy and handover scoring."""

from copy import deepcopy
from pathlib import Path

from iam_duties import DUTIES, validate
from lab_json import read_json
from scenario_runtime import load_grader
from . import evidence, rotation


FOLDER = Path(__file__).resolve().parents[1] / "scenarios/easy/iam-001"


def case_file(seed=0):
    case = read_json(FOLDER / "incident.json")
    case["original"] = read_json(FOLDER / "starter.json")
    case["duties"] = DUTIES
    records = read_json(FOLDER / "cloudtrail.json")["Records"]
    rotation.rotate(case, records, seed)
    case["trail"] = evidence.timeline(case, records)
    case["events"] = [e for e in case["trail"] if e["duty"]]
    case["changes"] = [e["id"] for e in case["trail"] if e["service"] == "iam"]
    case["desk"] = rotation.records_for_desk(case)
    if seed:
        verify_shift(case)
    return case


def verify_shift(case):
    # Check uniqueness and demonstrate that at least one valid repair preserves all services.
    grader = load_grader(FOLDER)
    event, sources = investigate(case, grader)
    changes = evidence.contributing(case, event, sources)
    if len(sources) != 2 or len(changes) != 2:
        raise ValueError("Shift must have two traceable grant paths.")
    repair = initial(case)
    repair.update(event=event["id"], sources=sources, citations=changes, guardrail="matrix")
    settings = repair["policy"]
    ids = case["policyIds"]
    for name, key in ids.items():
        if key == "shift-handover":
            settings["policies"][name] = ["view-status"]
    for role, names in settings["assignments"].items():
        settings["assignments"][role] = [
            n for n in names if all(role in DUTIES[d] for d in settings["policies"][n])]
    if not grade(case, repair, grader=grader)["passed"]:
        raise ValueError("The shift cannot be resolved with its duty roster.")


def initial(case):
    return {"event": "", "sources": [], "citations": [], "policy": deepcopy(case["original"]), "guardrail": ""}


def subset(values, choices):
    return (isinstance(values, list) and all(isinstance(v, str) and v in choices for v in values)
            and len(values) == len(set(values)))


def check_draft(case, draft):
    if not isinstance(draft, dict) or set(draft) != set(initial(case)):
        raise ValueError("Submit every part of the incident.")
    names = case["original"]["policies"]
    if draft["event"] not in [""] + [e["id"] for e in case["events"]] or not subset(draft["sources"], names):
        raise ValueError("Choose evidence from the original incident.")
    if not subset(draft["citations"], case["changes"]):
        raise ValueError("Choose unique IAM evidence from this case.")
    if draft["guardrail"] not in [""] + [g["id"] for g in case["guardrails"]]:
        raise ValueError("Choose an available handover check.")
    policy = draft["policy"]
    validate(policy)
    if (policy["policies"].keys() != names.keys()
            or any(not subset(values, DUTIES) for values in policy["policies"].values())
            or any(not subset(values, names) for values in policy["assignments"].values())):
        raise ValueError("Use the three original policies and list each selection only once.")


def investigate(case, grader):
    original = case["original"]
    outcomes = {(c.operation.actor, c.operation.action): c.observed for c in grader["grade"](original)}
    incidents = []
    for event in case["events"]:
        if event["time"] < case["handover"]["end"]:
            continue
        role, duty = event["role"], event["duty"]
        if event["decision"] != outcomes[role, duty]:
            raise ValueError("The shift log and original policy disagree.")
        if role not in DUTIES[duty] and event["decision"] == "allow":
            incidents.append(event)
    if len(incidents) != 1:
        raise ValueError("The shift log must contain one observed duty violation.")
    event = incidents[0]
    sources = grader["granted_by"](original, event["role"], event["duty"])
    return event, sources


def grade(case, draft, *, grader=None):
    check_draft(case, draft)
    if grader is None:
        grader = load_grader(FOLDER)
    event, sources = investigate(case, grader)
    policy = draft["policy"]
    checks = grader["grade"](policy)
    if len(checks) != 6 or any(c.observed not in ("allow", "deny") for c in checks):
        raise ValueError("Cannot verify all six decisions.")
    found = draft["event"] == event["id"]
    traced = found and set(draft["sources"]) == set(sources)
    changes = evidence.contributing(case, event, sources)
    supported = traced and set(draft["citations"]) == set(changes)
    if not changes:
        raise ValueError("Missing change history for this incident.")
    covered = draft["guardrail"] == "matrix"
    combined = [name for name, duties in policy["policies"].items()
                if {"publish-release", "update-access"}.issubset(duties)]
    # The model permits alternative assignment structures. Grade behavior, not a solution document.
    blocked = kept = 0
    details = []
    for check in checks:
        op = check.operation
        if check.passed:
            if check.expected == "deny":
                blocked += 20 if op.actor == event["role"] else 15
            else:
                kept += {"view-status": 5, "publish-release": 8, "update-access": 7}[op.action]
        recorded = [e["id"] for e in case["events"]
                    if e["time"] >= case["handover"]["end"] and (e["role"], e["duty"]) == (op.actor, op.action)]
        details.append({"events": recorded, "role": op.actor, "duty": op.action,
                        "required": check.expected,
                        "observed": check.observed, "passed": check.passed, "evidence": check.evidence,
                        "before": grader["granted_by"](case["original"], op.actor, op.action),
                        "after": grader["granted_by"](policy, op.actor, op.action)})
    categories = [
        ("Diagnosis", 10 * found + 5 * traced + 5 * supported, 20,
         "Cite each IAM change behind the active grants. Lookups do not alter permissions." if traced else
         "Trace the out-of-duty request to every original grant." if found else
         "Compare the recorded requests with the duty roster after the handover."),
        ("Containment", blocked, 35, "Check both cross-desk writes, including the one missing from the log."),
        ("Service continuity", kept, 25, "Both desks need status reads and their own write."),
        ("Policy hygiene", 0 if combined else 10, 10,
         "Separate the two write duties in every policy, including detached policies. Review " + ", ".join(combined)),
        ("Prevention", 10 if covered else 0, 10, "Check what a quiet shift might leave untested."),
    ]
    score = sum(item[1] for item in categories)
    result = {"score": score, "passed": score == 100, "checks": details,
              "categories": [{"name": n, "points": p, "max": m, "hint": h if p < m else ""}
                             for n, p, m, h in categories]}
    if result["passed"]:
        result["analysis"] = evidence.analysis(case, event, changes, details, draft)
        result["resolution"] = {"event": event["id"], "time": event["time"], "sources": sources}
    return result
