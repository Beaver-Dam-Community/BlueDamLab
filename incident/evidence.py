"""Interpret the fictional CloudTrail export for the IAM-001 duty roster."""

from datetime import datetime


def timeline(case, records):
    labels = case.pop("recordIds")
    ids = [r["eventID"] for r in records]
    if len(ids) != len(set(ids)) or set(ids) != set(labels) or len(set(labels.values())) != len(ids):
        raise ValueError("Each trail record needs a unique case reference.")
    operations = {(v["action"], v["key"]): k for k, v in case["operations"].items()}
    rows = []
    role_ids = {name: role for role, name in case["roles"].items()}
    for record in sorted(records, key=lambda r: r["eventTime"]):
        when = datetime.strptime(record["eventTime"], "%Y-%m-%dT%H:%M:%SZ")
        if when.date().isoformat() != case["date"]:
            raise ValueError("Unexpected shift date.")
        params = record["requestParameters"]
        role = record["userIdentity"]["sessionContext"]["sessionIssuer"]["userName"]
        role = role_ids.get(role, role)
        name = record["eventName"]
        service = record["eventSource"].split(".")[0]
        policy = params.get("policyArn", "").rsplit("/", 1)[-1]
        duty = operations.get((name, params.get("key"))) if (
            service == "s3" and params.get("bucketName") == case["bucket"] and role in case["roles"]) else None
        error = record.get("errorCode")
        if error and error != "AccessDenied":
            raise ValueError("Unknown outcome in the training trail.")
        rows.append({"id": labels[record["eventID"]], "time": when.time().isoformat(), "role": role,
                     "service": service, "action": name, "policy": policy, "target": params.get("roleName", ""),
                     "decision": "deny" if error else "allow", "duty": duty, "record": record})
    return rows


def contributing(case, event, sources):
    changes = []
    for row in case["trail"]:
        if (row["service"] != "iam" or row["policy"] not in sources or row["time"] >= event["time"]
                or row["decision"] != "allow"):
            continue
        params = row["record"]["requestParameters"]
        if ((row["action"] == "AttachRolePolicy" and row["target"] in (event["role"], case["roles"][event["role"]]))
                or (row["action"] == "CreatePolicyVersion" and params.get("setAsDefault") is True)):
            changes.append(row["id"])
    return changes


def analysis(case, event, changes, checks, draft):
    evidence = [row for row in case["trail"] if row["id"] in [event["id"], *changes]]
    changed = []
    for group in ("assignments", "policies"):
        for name, original in case["original"][group].items():
            current = draft["policy"][group][name]
            for item in sorted(set(original) ^ set(current)):
                changed.append({"group": group, "name": name, "item": item,
                                "change": "added" if item in current else "removed"})
    return {
        "ticket": case["ticket"], "date": case["date"],
        "summary": f'{case["roles"][event["role"]]} wrote {case["operations"][event["duty"]]["key"]} '
                   "after coverage ended. The log alone cannot identify the person or the content changed.",
        "cause": "The default handover version and an additional policy attachment each allowed this write. "
                 "Closing the ticket did not revoke either grant.",
        "exposure": "The other desk could also write outside its remit. No such write appears after "
                    "handback. The full duty check covers this unobserved permission.",
        "timeline": [{"time": row["time"], "id": row["id"], "eventID": row["record"]["eventID"],
                      "actor": case["roles"].get(row["role"], row["role"]), "action": row["action"],
                      "target": row["policy"] or row["record"]["requestParameters"]["key"]} for row in evidence],
        "edits": changed,
        "closed": [dict(role=c["role"], duty=c["duty"]) for c in checks if c["before"] and not c["after"]],
        "followUp": [
            "Records lead · Reconcile the affected object with its last approved version and preserve the audit record.",
            "Shift lead · Require evidence of rollback before closing temporary coverage tickets.",
            "Release lead · Test both permitted and prohibited duties after each handover."
        ],
    }
