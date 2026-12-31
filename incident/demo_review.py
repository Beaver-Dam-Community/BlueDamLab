"""Regrade a BlueDamLab demo download in memory, without extracting files."""

import re
from io import BytesIO
from zipfile import BadZipFile, ZIP_STORED, ZipFile

from lab_json import decode_json
from .demo_reports import GUIDE, MAX_BYTES, check_kms_batches
from .review import compare_grade, grade_evidence, pair_review, recalculate, restart_limit
from .store import valid_check_time, valid_position

_NAME = re.compile(r"(s3-003|iam-001|trail-001|kms-001)-local-replay-a([1-9]\d{0,15})-r([1-9]\d{0,15})"
                   r"-score(100|[1-9]?\d)\.json", re.ASCII)
_INVALID = "Choose the original ZIP from Download demo reports, including its guide and JSON files."
_TOO_LARGE = "The demo ZIP exceeds 8 MiB. Review individual JSON reports instead."


def _members(archive):
    """The lab writes a flat, uncompressed ZIP and lists the files at the end of its guide."""
    entries = archive.infolist()
    if sum(entry.file_size for entry in entries) > MAX_BYTES:
        raise ValueError(_TOO_LARGE)
    names = set()
    for entry in entries:
        if (entry.filename in names or entry.orig_filename != entry.filename
                or entry.compress_type != ZIP_STORED or entry.compress_size != entry.file_size
                or entry.flag_bits & 1 or (entry.filename != GUIDE and not _NAME.fullmatch(entry.filename))):
            raise ValueError(_INVALID)
        names.add(entry.filename)
    if GUIDE not in names or len(names) < 2:
        raise ValueError(_INVALID)
    names.remove(GUIDE)
    guide = archive.read(GUIDE).decode("utf-8")
    listed = guide.strip().rsplit("\n\n", 1)[-1].splitlines()
    if not guide.startswith("BlueDamLab | Demo reports\n") or len(listed) != len(names) or set(listed) != names:
        raise ValueError("The demo ZIP does not match the file list in its guide. Keep the original download.")
    return listed


def _check(name, data):
    scenario, attempt, revision, label = _NAME.fullmatch(name).groups()
    attempt, revision = int(attempt), int(revision)
    record = decode_json(data, "demo report")
    saved = record["report"]
    origin = record["replayCopy"]
    checked = origin["checked"]
    seed = record["replay"]["seed"] if scenario == "s3-003" else record["seed"]
    if (record["scenario"] != scenario or record["mode"] != "local" or type(seed) is not int
            or not valid_position(record["attempt"], record["revision"])
            or (record["attempt"], record["revision"]) != (attempt, revision)
            or origin["source"] != "workspace-history" or not valid_check_time(checked)
            or (scenario != "iam-001" and saved["checked"] != checked)
            or (scenario == "s3-003" and saved["inventory"]["observed"] != checked)):
        raise ValueError("Report identity differs from the download.")
    result = recalculate(record)
    differences = compare_grade(record, result)["differences"]
    if result["score"] != int(label):
        differences.append("filename score")
    check = dict(revision=revision, score=result["score"], passed=result["passed"])
    return scenario, attempt, seed, check, differences, record, result


def _verify_bundle(raw, *, comparisons=False):
    """Verify every check before summarizing the latest grade of each included incident."""
    if len(raw) > MAX_BYTES:
        raise ValueError(_TOO_LARGE)
    groups, shifts, mismatches = {}, {}, []
    newest, previous, oldest = {}, {}, {}
    kms_batches = []
    try:
        with ZipFile(BytesIO(raw)) as archive:
            names = _members(archive)
            for name in names:
                try:
                    scenario, attempt, seed, check, differences, record, grade = _check(name, archive.read(name))
                except (ValueError, KeyError, TypeError, AttributeError, IndexError, RecursionError, OverflowError) as exc:
                    raise ValueError(f"Cannot replay {name}. Check the original download and grader version.") from exc
                group = groups.setdefault(scenario, dict(scenario=scenario, attempt=attempt, checks=[]))
                checks = group["checks"]
                if (group["attempt"] != attempt or shifts.setdefault(scenario, seed) != seed
                        or (checks and checks[-1]["revision"] <= check["revision"])):
                    raise ValueError("Expected one shift per incident, listed newest revision first in the guide.")
                if comparisons and not checks and not differences:
                    group["latest"] = grade_evidence(record, grade)
                    group["restartLimit"] = restart_limit(record)
                if scenario == "kms-001":
                    kms_batches.append(record["batch"])
                checks.append(check)
                newest.setdefault(scenario, record)
                if comparisons:
                    if len(checks) == 2:
                        previous[scenario] = record
                    oldest[scenario] = record
                if differences:
                    mismatches.append(dict(file=name, differences=differences))
    except (BadZipFile, EOFError, UnicodeError, NotImplementedError, RuntimeError) as exc:
        raise ValueError(_INVALID) from exc
    if mismatches:
        return dict(status="mismatch", total=len(names), mismatches=mismatches), ()
    check_kms_batches(kms_batches)
    # Retain only the first and last two submissions for each incident.
    # A disputed check anywhere in the archive suppresses every comparison.
    for scenario, group in groups.items():
        group["checks"].reverse()
        if comparisons and len(group["checks"]) > 1:
            group["comparison"] = pair_review(oldest[scenario], newest[scenario])
            if len(group["checks"]) > 2:
                group["lastChange"] = pair_review(previous[scenario], newest[scenario])
    passed = all(group["checks"][-1]["passed"] for group in groups.values())
    result = dict(status="verified", total=len(names), incidents=list(groups.values()), passed=passed)
    return result, tuple(newest.values())


def review_bundle(raw, *, comparisons=False):
    result, _ = _verify_bundle(raw, comparisons=comparisons)
    return result


def _read(path):
    with path.open("rb") as stream:
        return stream.read(MAX_BYTES + 1)


def read_bundle(path):
    return review_bundle(_read(path))


def latest_reports(path):
    """Return editable inputs only if every check in the same ZIP reproduces."""
    result, latest = _verify_bundle(_read(path))
    if result["status"] != "verified":
        first = result["mismatches"][0]["file"]
        raise ValueError(f"The saved grade in {first} differs from replay. No demo was opened.")
    return latest


def bundle_summary(result):
    if result["status"] == "mismatch":
        yield "Demo reports | Saved results differ from local replay."
        for item in result["mismatches"]:
            yield item["file"] + " | " + ", ".join(item["differences"])
        yield "No completion verdict. Check the original ZIP and grader version."
        return
    count = "One saved grade matches" if result["total"] == 1 else f'{result["total"]} saved grades match'
    yield f"Demo reports | {count} local replay."
    for group in result["incidents"]:
        checks = group["checks"]
        for check in checks:
            yield (f'{group["scenario"].upper()} | Attempt {group["attempt"]} | '
                   f'Revision {check["revision"]} | {check["score"]}/100'
                   + (" | Latest" if check is checks[-1] else ""))
        if len(checks) > 2:
            previous, latest = checks[-2:]
            delta = latest["score"] - previous["score"]
            change = f"{delta:+d} points" if delta else "Same total"
            yield (f'{group["scenario"].upper()} | Latest change | Revisions '
                   f'{previous["revision"]} -> {latest["revision"]} | {change}')
    yield "Latest checks in this ZIP | " + ("Passed" if result["passed"] else "Needs work")
    yield "Local replay only. This does not establish authorship or AWS state."
