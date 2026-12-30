"""Scoped IAM-001 console resources and allow-only policy interpretation."""

from concurrent.futures import ThreadPoolExecutor
from itertools import product
from urllib.parse import unquote

from aws_s3_lab.template import grant
from lab_json import decode_json
from iam_operator import boundary, DESK
from verify_iam_live import DESKS, DUTIES, build, measure, path
from . import iam


POLICIES = {"shift-handover": "ShiftHandover", "release-desk": "ReleasePolicy", "access-desk": "AccessPolicy"}
BOUNDARY = "ExerciseBoundary"


class InvalidLab(ValueError):
    """Safe learner-facing feedback. Never include CLI output or credentials."""


def aliases(case):
    return {name: POLICIES[key] for name, key in case["policyIds"].items()}


def template(case=None):
    case = case or iam.case_file()
    original = case["original"]
    policies = aliases(case)
    stack = build([("console", original)])
    stack["Description"] = "Cloud Defense Lab IAM-001 console practice with synthetic records"
    resources = stack["Resources"]
    for name, logical in [*policies.items(), ("boundary", BOUNDARY)]:
        duties = DUTIES if logical == BOUNDARY else original["policies"][name]
        statements = [grant("Records", [DUTIES[d][0]], [path(0, d)]) for d in duties]
        resources[logical] = {"Type": "AWS::IAM::ManagedPolicy", "Properties": {
            "Description": "IAM-001 " + name,
            "PolicyDocument": {"Version": "2012-10-17", "Statement": statements}}}
    for role, logical in DESKS.items():
        props = resources[logical + "Role"]["Properties"]
        del props["Policies"]
        props["ManagedPolicyArns"] = [{"Ref": policies[name]} for name in original["assignments"][role]]
        props["PermissionsBoundary"] = {"Ref": BOUNDARY}
    return stack


def items(value):
    return value if isinstance(value, list) else [value]


def document(raw):
    if isinstance(raw, str):
        return decode_json(unquote(raw), "IAM policy")
    return raw


def parse_policy(raw, bucket, name):
    doc = document(raw)
    mapping = {(op.lower(), f"arn:aws:s3:::{bucket}/{path(0, key)}"): key
               for key, (op, _) in DUTIES.items()}
    error = InvalidLab(f"Review {name}. Use only Allow statements for the three listed action and object "
                       "pairs. Conditions, wildcards and extra permissions are outside this exercise.")
    if (not isinstance(doc, dict) or set(doc) - {"Version", "Statement", "Id"}
            or doc.get("Version") != "2012-10-17" or not doc.get("Statement")):
        raise error
    selected = set()
    for stmt in items(doc["Statement"]):
        if (not isinstance(stmt, dict) or set(stmt) - {"Sid", "Effect", "Action", "Resource"}
                or stmt.get("Effect") != "Allow" or not stmt.get("Action") or not stmt.get("Resource")):
            raise error
        for action, arn in product(items(stmt["Action"]), items(stmt["Resource"])):
            if (not isinstance(action, str) or not isinstance(arn, str)
                    or (action.lower(), arn) not in mapping):
                raise error
            selected.add(mapping[action.lower(), arn])
    return [d for d in DUTIES if d in selected]


def inventory(stack, account):
    summary = stack.cfn("list-stack-resources")["StackResourceSummaries"]
    ids = {entry["LogicalResourceId"]: entry["PhysicalResourceId"] for entry in summary}
    expected = stack.build()["Resources"]
    prefix = stack.name + "-"
    if (set(ids) != set(expected) or len(summary) != len(expected)
            or any(r["ResourceType"] != expected[r["LogicalResourceId"]]["Type"] for r in summary)):
        raise InvalidLab("The stack no longer has its original exercise resources.")
    for key, value in ids.items():
        if expected[key]["Type"] == "AWS::IAM::ManagedPolicy":
            if not value.startswith(f"arn:aws:iam::{account}:policy/{prefix}"):
                raise InvalidLab("Unexpected managed policy. Check the exercise stack.")
        elif not value.startswith(prefix):
            raise InvalidLab("Unexpected resource name. Check the exercise stack.")
    if BOUNDARY not in expected:
        ids[BOUNDARY] = stack.desk_boundary
    stack.functions = {key: ids[key] for key in (*DESKS.values(), "Auditor")}
    return ids


def read_settings(stack, ids):
    def read_policy(entry):
        name, logical = entry
        arn = ids[logical]
        version = stack.request("iam", "get-policy", "--policy-arn", arn)["Policy"]["DefaultVersionId"]
        policy = stack.request("iam", "get-policy-version", "--policy-arn", arn, "--version-id", version)
        if not policy["PolicyVersion"]["IsDefaultVersion"]:
            raise InvalidLab("The policy changed while grading. Wait for IAM to settle and retry.")
        doc = policy["PolicyVersion"]["Document"]
        if name == "boundary" and arn.endswith(":policy/" + DESK):
            if document(doc) != boundary(arn.split(":")[4]):
                raise InvalidLab("The protected operator boundary differs from its expected configuration.")
            return name, list(DUTIES)
        return name, parse_policy(doc, ids["Records"], name)

    def read_role(entry):
        actor, logical = entry
        args = ("--role-name", ids[logical + "Role"])
        role = stack.request("iam", "get-role", *args)["Role"]
        trust = document(role["AssumeRolePolicyDocument"])
        conditions = items(trust.get("Statement"))
        if (role.get("PermissionsBoundary", {}).get("PermissionsBoundaryArn") != ids[BOUNDARY]
                or len(conditions) != 1 or conditions[0].get("Effect") != "Allow"
                or items(conditions[0].get("Action")) != ["sts:AssumeRole"]
                or conditions[0].get("Principal") != {"Service": "lambda.amazonaws.com"}
                or set(conditions[0]) - {"Sid", "Effect", "Principal", "Action"}):
            raise InvalidLab("Restore the original Lambda trust and exercise boundary before grading.")
        inline = stack.request("iam", "list-role-policies", *args)["PolicyNames"]
        attached = stack.request("iam", "list-attached-role-policies", *args)["AttachedPolicies"]
        names = {ids[logical]: name for name, logical in POLICIES.items()}
        if inline or any(p["PolicyArn"] not in names for p in attached):
            raise InvalidLab("Only the three supplied managed policies may be attached to the desk roles.")
        return actor, sorted(names[p["PolicyArn"]] for p in attached)

    with ThreadPoolExecutor(max_workers=6) as pool:
        docs = pool.map(read_policy, [*POLICIES.items(), ("boundary", BOUNDARY)])
        roles = pool.map(read_role, DESKS.items())
        policies, assignments = dict(docs), dict(roles)
    if policies.pop("boundary") != list(DUTIES):
        raise InvalidLab("Restore the original exercise boundary before grading.")
    return {"policies": policies, "assignments": assignments}


def inspect(stack, ids, case, draft):
    settings = read_settings(stack, ids)
    names = {key: alias for alias, key in case["policyIds"].items()}
    snapshot = {**draft, "policy": {
        "policies": {names[p]: v for p, v in settings["policies"].items()},
        "assignments": {r: [names[p] for p in ps] for r, ps in settings["assignments"].items()}}}
    report = iam.grade(case, snapshot)
    # Erase only known, tagged fixtures so repeated checks start with the same bytes.
    if stack.invoke("Auditor", "cleanup").get("empty") is not True:
        raise InvalidLab("The auditor could not reset the synthetic objects.")
    trial = measure(stack.invoke, [("console", settings)])
    decisions = trial["cases"][0]["decisions"]
    if trial["matched"] != 6 or read_settings(stack, ids) != settings:
        raise InvalidLab("IAM policies and S3 results differed. Let changes propagate and check again.")
    for check in report["checks"]:
        row = next(r for r in decisions if (r["role"], r["duty"]) == (check["role"], check["duty"]))
        check["s3"] = {key: row[key] for key in ("operation", "key", "response", "writer_before", "writer_after")}
    return snapshot, report
