"""Run the saved IAM-001 revision with real, short-lived, stack-scoped S3 grants."""

import re
from threading import Thread

from aws_s3_lab.stack import Stack, progress
from verify_iam_live import build, measure
from iam_operator import configure


def check_options(profile, region):
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.@+=-]*", profile):
        raise ValueError("Choose a named training profile.")
    if not re.fullmatch(r"[a-z]{2}(?:-[a-z]+)+-[0-9]+", region):
        raise ValueError("Choose an AWS region such as ap-northeast-2.")


def compare(current, measured):
    baseline, submitted = measured["cases"]
    required = {(c["role"], c["duty"]): c["required"] for c in current["report"]["checks"]}
    original = {(r["role"], r["duty"]): r for r in baseline["decisions"]}
    rows = []
    for row in submitted["decisions"]:
        key = row["role"], row["duty"]
        rows.append({**row, "before": original[key]["aws"], "required": required[key],
                     "passed": row["aws"] == required[key]})
    if (len(rows) != 6 or set(original) != set(required)
            or {(r["role"], r["duty"]) for r in rows} != set(required) or measured["total"] != 12):
        raise ValueError("Incomplete AWS decisions.")
    met = sum(r["passed"] for r in rows)
    return {"checks": rows, "met": met, "matched": measured["matched"], "total": 12,
            "passed": current["report"]["passed"] and met == 6 and measured["matched"] == 12}


def run(store, run_id, current, stack, cases):
    phase = "checking"
    outcome = None
    created = False
    cleanup = None
    issue = None
    try:
        identity = stack.request("sts", "get-caller-identity")
        if not re.fullmatch(r"[0-9]{12}", identity["Account"]):
            raise ValueError("Missing AWS account.")
        configure(stack, identity)
        phase = "deploying"
        store.record(run_id, phase)
        stack.create()
        created = True
        phase = "testing"
        store.record(run_id, phase)
        outcome = compare(current, measure(stack.invoke, cases))
    except Exception as exc:
        # Never forward CLI output, paths, environment or credentials to the browser.
        progress(f"{stack.name}: {phase} failed ({type(exc).__name__}).")
        issue = {
            "checking": "Check your AWS CLI login and selected non-root training profile, then retry.",
            "deploying": "Deployment was interrupted. Check the named stack in CloudFormation.",
            "testing": "S3 verification was incomplete. An unexpected response cannot count as a denial.",
        }[phase]
    finally:
        if created:
            try:
                try:
                    store.record(run_id, "cleaning")
                finally:
                    cleanup = stack.cleanup()
            except Exception as exc:
                progress(f"{stack.name}: cleanup needs review ({type(exc).__name__}).")
                issue = "Could not confirm deletion. Inspect the named stack before continuing."
        if created and cleanup and cleanup.get("stack") == "DELETE_COMPLETE":
            status = "error" if issue else "complete"
        elif phase == "checking":
            status = "error"
        else:
            status = "attention"
        store.record(run_id, status, result=outcome, cleanup=cleanup, message=issue)
        progress(f"{stack.name}: {status}.")


def start(store, aws, payload):
    if (not isinstance(payload, dict) or set(payload) != {"attempt", "revision", "confirm"}
            or payload["confirm"] is not True or type(payload["attempt"]) is not int
            or type(payload["revision"]) is not int):
        raise ValueError("Confirm the saved revision and temporary AWS charges.")
    profile, region = aws
    check_options(profile, region)
    cases = []
    stack = Stack(profile, region, build=lambda: build(cases), kind="iam", cleaners=("Auditor",))
    run_id, current = store.reserve(payload["attempt"], payload["revision"], stack)
    cases.extend([("original", store.case["original"]), ("submission", current["draft"]["policy"])])
    # The HTTP request may disconnect. Finish the cleanup even when the server receives Ctrl+C.
    thread = Thread(target=run, args=(store, run_id, current, stack, cases), daemon=False)
    try:
        thread.start()
    except RuntimeError:
        store.record(run_id, "error", message="Could not start the AWS check.")
        raise ValueError("Could not start the AWS check.") from None
    return store.state()
