"""Compare iam-001 with AWS IAM's custom policy simulator, using fictional objects only."""

import argparse
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from iam_duties import ROLES, validate
from lab_json import read_json
from scenario_runtime import load_grader


FOLDER = Path(__file__).resolve().parent / "scenarios/easy/iam-001"
BUCKET = "arn:aws:s3:::cdl-fictional-release-desk/"
OPERATIONS = {
    "view-status": ("s3:GetObject", BUCKET + "status.json"),
    "publish-release": ("s3:PutObject", BUCKET + "release.json"),
    "update-access": ("s3:PutObject", BUCKET + "register.json"),
}
ACTIONS = sorted({action for action, _ in OPERATIONS.values()})
RESOURCES = [arn for _, arn in OPERATIONS.values()]


def fixtures():
    for name in ("starter", "weekend-cover", "weekday-return"):
        yield name, read_json(FOLDER / (name + ".json"))
    partial = read_json(FOLDER / "starter.json")
    partial["policies"]["shift-handover"] = ["view-status"]
    yield "Narrow just the shared policy", partial
    for name, case in read_json(FOLDER / "cases.json").items():
        if "checks" in case:
            yield name, case["settings"]


def policy_documents(settings, role):
    validate(settings)
    documents = []
    for policy in dict.fromkeys(settings["assignments"][role]):
        statements = []
        for duty in dict.fromkeys(settings["policies"][policy]):
            action, resource = OPERATIONS[duty]
            statements.append({"Effect": "Allow", "Action": action, "Resource": resource})
        if statements:
            documents.append(json.dumps({"Version": "2012-10-17", "Statement": statements}, separators=(",", ":")))
    if not documents:
        raise ValueError("A simulation fixture must include at least one grant per role.")
    return tuple(sorted(documents))


def simulate(profile, documents):
    command = ["aws", "iam", "simulate-custom-policy", "--profile", profile,
               "--region", "us-east-1", "--no-cli-pager", "--output", "json",
               "--cli-connect-timeout", "8", "--cli-read-timeout", "15",
               "--policy-input-list", *documents, "--action-names", *ACTIONS, "--resource-arns", *RESOURCES]
    result = subprocess.run(command, capture_output=True, timeout=60)
    if result.returncode:
        code = re.search(rb"An error occurred \(([a-zA-Z0-9.]+)\)", result.stderr)
        detail = code[1].decode("ascii") if code else f"CLI exit {result.returncode}"
        raise ValueError(f"AWS simulation unavailable ({detail}). Check the named profile and simulator permission.")
    return json.loads(result.stdout)


def decisions(response):
    # A single denied resource can make the action summary deny the entire batch.
    # Only resource-specific entries measure the three operations in the exercise.
    matrix = {}
    if response.get("IsTruncated"):
        raise ValueError("Incomplete AWS simulation.")
    for action in response["EvaluationResults"]:
        if action.get("MissingContextValues"):
            raise ValueError("The simulation requires additional context.")
        for row in action["ResourceSpecificResults"]:
            key = action["EvalActionName"], row["EvalResourceName"]
            result = row["EvalResourceDecision"]
            if key in matrix or row.get("MissingContextValues") or result not in ("allowed", "implicitDeny"):
                raise ValueError("Unexpected IAM decision or duplicate resource.")
            matrix[key] = "allow" if result == "allowed" else "deny"
    if set(matrix) != {(action, arn) for action in ACTIONS for arn in RESOURCES}:
        raise ValueError("The IAM response did not cover the requested resources.")
    if any(result == "allow" for key, result in matrix.items() if key not in OPERATIONS.values()):
        raise ValueError("The translation granted access outside the three exercise operations.")
    return {duty: matrix[pair] for duty, pair in OPERATIONS.items()}


def compare(simulator):
    grade = load_grader(FOLDER)["grade"]
    cache = {}
    cases = []
    for name, settings in fixtures():
        checks = grade(settings)
        local = {(check.operation.actor, check.operation.action): check.observed for check in checks}
        if len(checks) != 6 or set(local) != {(role, duty) for role in ROLES for duty in OPERATIONS}:
            raise ValueError("Expected exactly one local decision per role and duty.")
        results = []
        for role in ROLES:
            documents = policy_documents(settings, role)
            if documents not in cache:
                cache[documents] = decisions(simulator(documents))
            for duty, aws in cache[documents].items():
                observed = local[role, duty]
                if observed not in ("allow", "deny"):
                    raise ValueError("A local decision is unavailable.")
                results.append({"role": role, "duty": duty, "local": observed, "aws": aws,
                                "match": aws == observed})
        cases.append({"case": name, "requirements_passed": sum(c.passed for c in checks), "decisions": results})
    rows = [row for case in cases for row in case["decisions"]]
    return {"scenario": "iam-001", "method": "iam:SimulateCustomPolicy", "simulations": len(cache),
            "matched": sum(row["match"] for row in rows), "total": len(rows), "cases": cases}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", required=True, help="AWS CLI profile with iam:SimulateCustomPolicy")
    parser.add_argument("--json", action="store_true", help="Print a report with individual decisions")
    args = parser.parse_args()
    if not args.profile.strip() or args.profile.startswith("-"):
        parser.error("Specify a named AWS profile.")
    try:
        report = compare(lambda documents: simulate(args.profile, documents))
    except (ValueError, KeyError, TypeError, OSError, subprocess.TimeoutExpired) as exc:
        print(f"Verification unavailable: {exc}" if isinstance(exc, ValueError)
              else f"Verification unavailable ({type(exc).__name__}). Check AWS CLI and fixture inputs.",
              file=sys.stderr)
        return 2
    report["checked_at"] = datetime.now(timezone.utc).isoformat()
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        for case in report["cases"]:
            count = sum(row["match"] for row in case["decisions"])
            print(f"{case['case']} | policy {case['requirements_passed']}/6 | AWS agreement {count}/6")
            for row in case["decisions"]:
                if not row["match"]:
                    print(f"  {row['role']} / {row['duty']} | local {row['local']} | AWS {row['aws']}")
        print(f"{report['matched']}/{report['total']} decisions matched the IAM simulator.")
    return 0 if report["matched"] == report["total"] else 1


if __name__ == "__main__":
    sys.exit(main())
