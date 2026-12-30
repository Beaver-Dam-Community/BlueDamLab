"""Print a CloudFormation template offline or explicitly run the two S3 checks on AWS."""

import argparse
import json
import subprocess
import sys
import time
from datetime import datetime, timezone

from . import evidence, template
from .stack import Stack, progress


def run(stack):
    stack.create()
    try:
        ready = time.monotonic() + 15 * 60
        before = stack.invoke("Restorer", "preflight")
        evidence.preflight(before)
        seeded = stack.invoke("Inspector", "seed")
        retention = evidence.retention(seeded)
        progress("Checked lifecycle rules and expiration headers. Allowing 15 minutes for S3 versioning.")
        time.sleep(max(0, ready - time.monotonic()))
        publication = stack.invoke("Publisher", "publish")
        restored = stack.invoke("Restorer", "restore")
        recovery = evidence.recovery(before, publication, restored)
        if retention != evidence.retention(stack.invoke("Inspector", "inspect")):
            raise ValueError("The lifecycle observations changed during the run.")
    finally:
        progress(f"Cleaning up {stack.name}.")
        cleanup = stack.cleanup()
    return {"region": stack.region, "finished_utc": datetime.now(timezone.utc).isoformat(),
            "recovery-001": recovery, "retention-001": retention, "cleanup": cleanup}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true", help="Provision and test a temporary AWS stack. Charges may apply.")
    parser.add_argument("--profile", help="Explicit AWS CLI profile for the training account")
    parser.add_argument("--region", help="Deployment region")
    args = parser.parse_args()
    if not args.execute:
        if args.profile or args.region:
            parser.error("Use --execute for an AWS run. Omit all arguments for the offline template.")
        print(json.dumps(template.build(), indent=2))
        return 0
    if not all(value and value.strip() and not value.startswith("-") for value in (args.profile, args.region)):
        parser.error("Specify both --profile and --region.")
    try:
        report = run(Stack(args.profile, args.region))
    except (KeyError, ValueError, RuntimeError, OSError, subprocess.SubprocessError) as exc:
        progress(f"AWS verification incomplete: {exc}")
        return 2
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
