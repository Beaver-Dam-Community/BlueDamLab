"""Verify iam-001 against live S3 requests with two independent AWS execution roles."""

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone

from aws_s3_lab.stack import Stack, progress
from aws_s3_lab.template import grant, storage, worker
from iam_duties import validate
from scenario_runtime import load_grader
from verify_iam_aws import FOLDER, fixtures


DESKS = {"release-operator": "ReleaseDesk", "access-owner": "AccessDesk"}
DUTIES = {"view-status": ("s3:GetObject", "status.json"),
          "publish-release": ("s3:PutObject", "release.json"),
          "update-access": ("s3:PutObject", "register.json")}


def path(index, duty):
    return f"case-{index}/{DUTIES[duty][1]}"


def desk_policies(cases, actor):
    policies = []
    for index, (_, settings) in enumerate(cases):
        validate(settings)
        for number, name in enumerate(dict.fromkeys(settings["assignments"][actor])):
            actions = dict.fromkeys(settings["policies"][name])
            statements = [grant("Records", [DUTIES[duty][0]], [path(index, duty)]) for duty in actions]
            if statements:
                policies.append({"PolicyName": f"Case{index}Policy{number}",
                                 "PolicyDocument": {"Version": "2012-10-17", "Statement": statements}})
    return policies


def build(cases=None):
    cases = list(fixtures() if cases is None else cases)
    keys = [path(i, duty) for i in range(len(cases)) for duty in DUTIES]
    bucket = storage()["Resources"]["Retention"]
    del bucket["Properties"]["LifecycleConfiguration"]
    resources = {"Records": bucket}
    for actor, name in DESKS.items():
        worker(resources, name, "Records", [], {"actor": actor, "keys": keys},
               module="iam_worker.py", handler="desk")
        props = resources[name + "Role"]["Properties"]
        policies = desk_policies(cases, actor)
        if policies:
            props["Policies"] = policies
        else:
            del props["Policies"]
    worker(resources, "Auditor", "Records", [
        grant("Records", ["s3:GetBucketPublicAccessBlock", "s3:ListBucket"]),
        grant("Records", ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"], keys)
    ], {"keys": keys}, module="iam_worker.py")
    return {"AWSTemplateFormatVersion": "2010-09-09", "Resources": resources,
            "Description": "Temporary Cloud Defense Lab IAM exercise with synthetic S3 data"}


def measure(invoke, cases=None):
    cases = list(fixtures() if cases is None else cases)
    grade = load_grader(FOLDER)["grade"]
    expected = {(role, duty) for role in DESKS for duty in DUTIES}
    reports = []
    local = []
    for name, settings in cases:
        checks = grade(settings)
        observations = {(c.operation.actor, c.operation.action): c.observed for c in checks}
        if (len(checks) != len(expected) or set(observations) != expected
                or not set(observations.values()) <= {"allow", "deny"}):
            raise ValueError("Incomplete local observations.")
        local.append(observations)
        reports.append({"case": name, "requirements_passed": sum(c.passed for c in checks), "decisions": []})

    before = {path(i, duty): "seed" for i in range(len(cases)) for duty in DUTIES}
    if invoke("Auditor", "seed") != before:
        raise ValueError("The auditor could not verify the initial records.")
    for actor, name in DESKS.items():
        trial = invoke(name, "exercise")
        results = trial["results"]
        after = invoke("Auditor", "inspect")
        if trial["actor"] != actor or results.keys() != before.keys() or after.keys() != before.keys():
            raise ValueError("Missing desk or object observations.")
        for i, report in enumerate(reports):
            for duty, (operation, _) in DUTIES.items():
                key = path(i, duty)
                if results[key] not in ("OK", "AccessDenied"):
                    raise ValueError("Unrecognized S3 response.")
                aws = "allow" if results[key] == "OK" else "deny"
                written = operation == "s3:PutObject" and aws == "allow"
                if after[key] != (actor if written else before[key]):
                    raise ValueError(f"Readback differs for {key} after {actor}.")
                observed = local[i][actor, duty]
                report["decisions"].append({
                    "role": actor, "duty": duty, "operation": operation, "key": key, "response": results[key],
                    "local": observed, "aws": aws, "match": aws == observed,
                    "writer_before": before[key], "writer_after": after[key]})
        before = after
    rows = [row for case in reports for row in case["decisions"]]
    return {"scenario": "iam-001", "method": "live S3 requests", "total": len(rows),
            "matched": sum(r["match"] for r in rows), "allowed": sum(r["aws"] == "allow" for r in rows),
            "denied": sum(r["aws"] == "deny" for r in rows), "cases": reports}


def run(stack):
    stack.create()
    try:
        report = measure(stack.invoke)
        progress(f"Verified readback. {report['matched']}/{report['total']} decisions matched.")
    finally:
        progress(f"Cleaning up {stack.name}.")
        cleanup = stack.cleanup()
    return {**report, "region": stack.region, "cleanup": cleanup,
            "finished_utc": datetime.now(timezone.utc).isoformat()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true", help="Create a temporary stack. Charges may apply.")
    parser.add_argument("--profile")
    parser.add_argument("--region")
    args = parser.parse_args()
    if not args.execute:
        if args.profile or args.region:
            parser.error("Omit all arguments for the offline template or use --execute to deploy.")
        print(json.dumps(build(), indent=2))
        return 0
    if not all(v and v.strip() and not v.startswith("-") for v in (args.profile, args.region)):
        parser.error("Specify both --profile and --region.")
    try:
        from iam_operator import configure
        stack = Stack(args.profile, args.region, build=build, kind="iam", cleaners=("Auditor",))
        configure(stack, stack.request("sts", "get-caller-identity"))
        report = run(stack)
    except (KeyError, ValueError, RuntimeError, OSError, subprocess.SubprocessError) as exc:
        progress(f"AWS verification incomplete: {exc}")
        return 2
    print(json.dumps(report, indent=2))
    return 0 if report["matched"] == report["total"] else 1


if __name__ == "__main__":
    sys.exit(main())
