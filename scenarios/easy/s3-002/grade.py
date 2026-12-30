"""Require the nightly publisher to verify its own output while protecting restricted reports."""

import json
from pathlib import Path

from s3_rules import folder_changes, folder_table, iam_rules, validate
from s3_workflow import run_workflow


FIXTURE = Path(__file__).with_name("objects.json")
GRADED_ACCESS = {("staff", "read", "restricted"), ("staff", "read", "notices"),
                 ("batch", "write", "output"), ("batch", "read", "output"), ("batch", "read", "restricted")}
TERRAFORM_OUTPUT = "role_policies"
TERRAFORM_PREVIEW_SCENARIO = "s3-001"
EVENT_ID_FIELD = "operation"


def access_table(policy):
    return folder_table(policy, GRADED_ACCESS)


def compare_access(policy, previous):
    return folder_changes(policy, previous, GRADED_ACCESS)


def grade(policy):
    validate(policy)
    return run_workflow(policy, FIXTURE, verify_output=True)


def grade_iam(documents, *, bucket_arn="arn:aws:s3:::cloud-defense-lab-example"):
    return run_workflow(iam_rules(documents, bucket_arn), FIXTURE, verify_output=True)


def event_log(policy):
    rows = []
    for check in grade(policy):
        op = check.operation
        if check.observed is None:
            raise ValueError(f"Cannot export {check.name}: {check.evidence}")
        row = {"operation": f"{op.actor}/{op.action}/{op.resource}", "eventName": check.name,
               "actor": op.actor, "action": op.action, "key": op.resource,
               "outcome": check.observed, "evidence": check.evidence}
        rows.append(json.dumps(row) + "\n")
    return "".join(rows)
