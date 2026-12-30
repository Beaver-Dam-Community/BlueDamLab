"""Run an isolated S3 Lifecycle deletion check, using a past expiration date."""

import argparse
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from aws_s3_lab.expiration import build, evaluate
from aws_s3_lab.stack import Stack, progress


def resume(stack, name):
    if not re.fullmatch(r"cdl-expiry-live-[0-9a-f]{12}", name):
        raise ValueError("Supply the temporary stack name printed at startup.")
    item = stack.request("cloudformation", "describe-stacks", "--stack-name", name)["Stacks"][0]
    tags = {tag["Key"]: tag["Value"] for tag in item.get("Tags", [])}
    if (item["StackName"] != name or item["StackStatus"] != "CREATE_COMPLETE"
            or tags.get("Project") != "CloudDefenseLab" or tags.get("Purpose") != "TemporaryEXPIRYTest"):
        raise ValueError("Expected a completed Cloud Defense Lab expiration test stack.")
    stack.name = name
    stack.stack_id = item["StackId"]
    original = stack.cfn("get-template")["TemplateBody"]
    if isinstance(original, str):
        original = json.loads(original)
    if original != build():
        raise ValueError("Deployed template differs from this checkout. Use the original revision.")


def observe(stack, start=False):
    directory = Path(__file__).resolve().parent / "dist" / stack.name
    directory.mkdir(parents=True, exist_ok=True)
    if start:
        stack.create()
    data = stack.invoke("Observer", "seed" if start else "inspect")
    report = {"scenario": "retention-001", "method": "past-date expiration", "region": stack.region,
              "stack": stack.name, "checked_at": datetime.now(timezone.utc).isoformat(),
              "evidence": data, **evaluate(data)}
    checkpoint = directory / ("initial.json" if start else "latest.json")
    checkpoint.write_text(json.dumps(report, indent=2), encoding="utf-8")
    if report["status"] == "passed":
        progress("All expiration events, missing objects and protected controls confirmed. Removing test stack.")
        report["cleanup"] = stack.cleanup()
        report["finished_utc"] = datetime.now(timezone.utc).isoformat()
        (directory / "verified.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--start", action="store_true", help="Create a temporary stack. AWS charges may apply.")
    mode.add_argument("--check", metavar="STACK", help="Recheck this run and remove the stack on success.")
    parser.add_argument("--profile")
    parser.add_argument("--region")
    args = parser.parse_args()
    if not args.start and args.check is None:
        if args.profile or args.region:
            parser.error("Omit all arguments for the offline template.")
        print(json.dumps(build(), indent=2))
        return 0
    if not all(v and v.strip() and not v.startswith("-") for v in (args.profile, args.region)):
        parser.error("Specify the training profile and deployment region.")
    stack = Stack(args.profile, args.region, build=build, kind="expiry", cleaners=("Observer",))
    try:
        if args.check is not None:
            resume(stack, args.check)
        report = observe(stack, args.start)
    except (KeyError, ValueError, RuntimeError, OSError, subprocess.SubprocessError) as exc:
        progress(f"Expiration check incomplete: {exc}")
        return 2
    print(json.dumps(report, indent=2))
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    sys.exit(main())
