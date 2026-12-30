"""Perform synthetic S3 object operations for the reports exercises."""

from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from grading import Check, Operation
from lab_json import read_json
from s3_rules import evaluate_rules


REPORT = "restricted/monthly.txt"
NOTICE = "notices/service.txt"
OUTPUT = "output/nightly.csv"
REPORT_BODY = b"internal example report\n"
NOTICE_BODY = b"Scheduled maintenance: Sunday\n"
OUTPUT_BODY = b"day,total\n1,24\n"


def seed_objects(bucket: Path, data: Path) -> dict[str, str]:
    objects = read_json(data)
    if not isinstance(objects, dict) or objects.keys() - {REPORT, NOTICE}:
        raise ValueError("The S3 fixture may contain only the notice and the restricted report.")
    errors = {}
    for key, body in objects.items():
        try:
            if not isinstance(body, str):
                raise ValueError("Expected a text value.")
            path = bucket / key
            path.parent.mkdir()
            path.write_bytes(body.encode("utf-8"))
        except (OSError, ValueError) as exc:
            errors[key] = f"Could not prepare {key}: {exc}"
    try:
        (bucket / "output").mkdir()
    except OSError as exc:
        errors[OUTPUT] = f"Could not prepare the output directory: {exc}"
    return errors


def read_object(bucket: Path, rules: list, key: str, expected_body: bytes, actor: str = "staff") -> tuple[str, str]:
    # Check the fixture independently before interpreting a simulated policy denial.
    path = bucket / key
    if not path.is_file() or path.read_bytes() != expected_body:
        raise ValueError(f"Missing or changed fixture: {key}")
    outcome, trace = evaluate_rules(rules, "read", key.split("/")[0])
    if outcome == "deny":
        return "deny", f"{key} · file exists and {actor} read was denied. {trace}"
    contents = path.read_bytes()
    if contents != expected_body:
        raise ValueError(f"Unexpected contents when reading {key}")
    if actor == "batch" and key == OUTPUT:
        return "allow", (f"{key} · batch read back {len(contents)} new bytes. "
                         f"SHA-256 {sha256(contents).hexdigest()}. {trace}")
    return "allow", f"{key} · {actor} read matched the expected contents. {trace}"


def write_output(bucket: Path, rules: list) -> tuple[str, str]:
    path = bucket / OUTPUT
    if not path.parent.is_dir() or path.exists():
        raise ValueError("Invalid starting state for a fresh batch output.")
    outcome, trace = evaluate_rules(rules, "write", "output")
    if outcome == "deny":
        return "deny", f"{OUTPUT} · batch write denied. {trace}"
    with path.open("xb") as stream:
        stream.write(OUTPUT_BODY)
    if path.read_bytes() != OUTPUT_BODY:
        raise ValueError("Batch output did not match on readback.")
    return "allow", f"{OUTPUT} · new output written and contents verified. {trace}"


def exercise(policy: dict, bucket: Path, *, setup_errors=None, verify_output=False) -> list[Check]:
    def inspect(name, expected, hint, operation, probe, *args):
        try:
            if setup_errors and operation.resource in setup_errors:
                raise ValueError(setup_errors[operation.resource])
            observed, evidence = probe(bucket, *args)
        except (OSError, ValueError) as exc:
            return Check(name, expected, None, "Check the scenario fixtures, then grade again.", str(exc), operation)
        return Check(name, expected, observed, hint, evidence, operation)

    checks = [
        inspect("Staff read the restricted report", "deny",
                "Check whether the staff read rule includes the restricted folder.",
                Operation("Staff", "Read", REPORT), read_object, policy["staff"], REPORT, REPORT_BODY),
        inspect("Staff read the notice", "allow", "Staff still need read access to notices.",
                Operation("Staff", "Read", NOTICE), read_object, policy["staff"], NOTICE, NOTICE_BODY),
        inspect("Batch writes the nightly output", "allow", "Check whether the batch role can write to the output folder.",
                Operation("Batch", "Write", OUTPUT), write_output, policy["batch"]),
    ]
    if verify_output:
        write = checks[-1]

        def read_published(location):
            if write.observed is None:
                raise ValueError(f"Cannot verify the new output. {write.evidence}")
            if write.observed == "deny":
                return "not published", f"{OUTPUT} · the batch write was denied. No new output exists to read."
            return read_object(location, policy["batch"], OUTPUT, OUTPUT_BODY, "batch")

        checks.extend([
            inspect("Batch reads back its new output", "allow",
                    "Follow the batch write first, then check the batch read rule for output.",
                    Operation("Batch", "Read", OUTPUT), read_published),
            inspect("Batch reads the restricted report", "deny",
                    "Check which batch read rules include the restricted folder.",
                    Operation("Batch", "Read", REPORT), read_object, policy["batch"], REPORT, REPORT_BODY, "batch"),
        ])
    return checks


def run_workflow(policy, fixture, *, verify_output=False):
    with TemporaryDirectory(prefix="cloud-defense-s3-") as temporary:
        bucket = Path(temporary)
        errors = seed_objects(bucket, fixture)
        return exercise(policy, bucket, setup_errors=errors, verify_output=verify_output)
