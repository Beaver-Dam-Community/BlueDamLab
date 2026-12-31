"""Human-readable differences between two replayed submissions from one shift."""

import json


def selections(values):
    # Checkbox order does not change a finding, policy or assignment.
    return ", ".join(sorted(values)) or "None"


def iam_answers(draft, case):
    guardrails = {item["id"]: item["label"] for item in case["guardrails"]}
    fields = {
        "Recorded request": draft["event"] or "Not selected",
        "Grant sources": selections(draft["sources"]),
        "IAM citations": selections(draft.get("citations", [])),
        "Next handover": guardrails.get(draft["guardrail"], "Not selected"),
    }
    policy = draft["policy"]
    for name in case["original"]["policies"]:
        duties = policy["policies"][name]
        fields["Actions in " + name] = selections(case["operations"][d]["label"] for d in duties)
    for role, label in case["roles"].items():
        fields["Policies for " + label] = selections(policy["assignments"][role])
    return fields


def trail_answers(draft):
    from .trail import CAUSES

    return {
        "First missing record": draft["event"] or "Not selected",
        "Root cause": CAUSES.get(draft["cause"], "Not selected"),
        "Management writes": "On" if draft["management"] else "Off",
        "Object reads": "On" if draft["read"] else "Off",
        "Object writes": "On" if draft["write"] else "Off",
        # Keep quotes and spaces visible, including a single trailing space.
        "Object ARN starts with": json.dumps(draft["prefix"], ensure_ascii=False),
    }


def kms_answers(draft, desk):
    from .kms import GRANTS

    return {
        "First unexpected read": draft["event"] or "Not selected",
        "Grant behind the read": GRANTS.get(draft["grant"], "Not selected"),
        **{f"{label} grant": "Keep" if draft[key] else "Remove" for key, label in GRANTS.items()},
        "Recovery match": draft["match"].title(),
        f"Require Desk={desk}": "Yes" if draft["desk"] else "No",
        "Require Kind=backup": "Yes" if draft["kind"] else "No",
    }


def s3_answers(replay):
    from .recovery import layout

    refs, _ = layout(replay["seed"])
    version_ids = ["local-" + ref for ref in refs]
    version_ids.extend(f"local-copy-{i + 1}" for i in range(len(replay["copies"])))
    removed = set(replay["removed"])
    # A copy made from a copy also records the matching original content.
    # Never infer which version the learner clicked from these indexes.
    return {
        "Incident event": replay["event"] or "Not selected",
        "Recovery source": replay["choice"] or "Not selected",
        "Copy contents in order": ", ".join(refs[i] for i in replay["copies"]) or "None",
        "Removed versions": ", ".join(v for v in version_ids if v in removed) or "None",
    }


def answer_changes(baseline, current):
    """Only call after input validation and matching both grades and shift seeds."""
    records = (baseline, current)
    scenario = current["scenario"]
    if scenario == "iam-001":
        from .iam import case_file
        case = case_file(current["seed"])
        first, last = (iam_answers(record["draft"], case) for record in records)
    elif scenario == "trail-001":
        first, last = (trail_answers(record["draft"]) for record in records)
    elif scenario == "kms-001":
        from .kms import case_file
        desk = case_file(current["seed"])["desk"]
        first, last = (kms_answers(record["draft"], desk) for record in records)
    else:
        first, last = (s3_answers(record["replay"]) for record in records)
    return [{"name": name, "before": first[name], "after": value}
            for name, value in last.items() if first[name] != value]
