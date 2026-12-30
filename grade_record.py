"""Record a local attempt as data and replay it using the installed grader."""

import hashlib
import re
from pathlib import Path
from tempfile import TemporaryDirectory

from grading import build_report
from lab_json import canonical


FORMAT = "cloud-defense-lab/grade-record/1"


def make_record(folder, settings, evaluate, *, iam_policies=False, bucket_arn=None):
    data = canonical(settings)
    with TemporaryDirectory(prefix="cloud-defense-record-") as temporary:
        snapshot = Path(temporary) / "settings.json"
        snapshot.write_bytes(data)
        checks = (evaluate(folder, snapshot, iam_policies=True, bucket_arn=bucket_arn)
                  if iam_policies else evaluate(folder, snapshot))
    return {
        "format": FORMAT,
        "scenario": folder.name,
        "input": {"kind": "iam-policies" if iam_policies else "settings", "bucket_arn": bucket_arn},
        "settings": settings,
        "settings_sha256": hashlib.sha256(data).hexdigest(),
        "grade": build_report(folder.name, checks),
    }


def replay_record(record, catalog, evaluate):
    fields = {"format", "scenario", "input", "settings", "settings_sha256", "grade"}
    if not isinstance(record, dict) or set(record) != fields or record["format"] != FORMAT:
        raise ValueError("Select a Cloud Defense Lab version 1 grade record.")
    scenario = record["scenario"]
    if not isinstance(scenario, str) or scenario not in catalog:
        raise ValueError("The record must name an exercise in the installed catalog.")
    source = record["input"]
    if not isinstance(source, dict) or set(source) != {"kind", "bucket_arn"}:
        raise ValueError("The record must describe its input format and optional bucket ARN.")
    kind, bucket = source["kind"], source["bucket_arn"]
    if kind not in ("settings", "iam-policies") or (
        bucket is not None and (kind != "iam-policies" or not isinstance(bucket, str) or not bucket)
    ):
        raise ValueError("Choose settings or IAM policies as the recorded input format.")
    digest = record["settings_sha256"]
    if not isinstance(digest, str) or not re.fullmatch("[a-f0-9]{64}", digest):
        raise ValueError("The recorded settings require a SHA-256 checksum.")
    previous = record["grade"]
    if not isinstance(previous, dict) or not isinstance(previous.get("checks"), list):
        raise ValueError("The record must contain its original grade and checks.")
    earlier = {}
    for check in previous["checks"]:
        if not isinstance(check, dict) or not isinstance(check.get("name"), str) or check["name"] in earlier:
            raise ValueError("Each recorded check needs a distinct name.")
        earlier[check["name"]] = check

    new = make_record(catalog[scenario], record["settings"], evaluate, iam_policies=kind == "iam-policies",
                      bucket_arn=bucket)
    grade = new["grade"]
    current = {check["name"]: check for check in grade["checks"]}
    changed = [name for name in dict.fromkeys([*current, *earlier])
               if canonical(earlier.get(name)) != canonical(current.get(name))]
    return {
        "scenario": scenario,
        "settings_match": digest == new["settings_sha256"],
        "grade_matches": canonical(previous) == canonical(grade),
        "changed_checks": changed,
        "grade": grade,
    }
