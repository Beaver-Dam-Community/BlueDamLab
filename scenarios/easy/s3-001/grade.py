"""Check access to the restricted report, staff notice and nightly output."""

from pathlib import Path

from s3_rules import evaluate_rules, folder_changes, folder_table, iam_rules, validate
from s3_workflow import NOTICE, NOTICE_BODY, OUTPUT, OUTPUT_BODY, REPORT, REPORT_BODY, exercise, run_workflow, seed_objects


GRADED_ACCESS = {("staff", "read", "restricted"), ("staff", "read", "notices"), ("batch", "write", "output")}
TERRAFORM_OUTPUT = "role_policies"
FIXTURE = Path(__file__).with_name("objects.json")


def seed(bucket):
    return seed_objects(bucket, FIXTURE)


def access_table(policy):
    return folder_table(policy, GRADED_ACCESS)


def compare_access(policy, previous):
    return folder_changes(policy, previous, GRADED_ACCESS)


def grade_validated(policy):
    return run_workflow(policy, FIXTURE)


def grade(policy):
    validate(policy)
    return grade_validated(policy)


def grade_iam(documents, *, bucket_arn="arn:aws:s3:::cloud-defense-lab-example"):
    return grade_validated(iam_rules(documents, bucket_arn))
