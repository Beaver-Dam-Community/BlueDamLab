"""Independent local report replay and optional comparison with the saved grade."""

from lab_json import canonical


def recalculate(record):
    scenario = record.get("scenario") if isinstance(record, dict) else None
    if scenario == "trail-001":
        from .trail import review
        return review(record)
    if scenario == "s3-003":
        from .recovery import review
        return review(record)
    if scenario == "iam-001":
        from .iam import case_file, grade
        draft = record.get("draft")
        if isinstance(draft, dict):
            draft = {"citations": [], **draft}  # Older exports predate citations.
        return grade(case_file(record.get("seed", 0)), draft)
    raise ValueError("Choose an IAM-001, S3-003 or TRAIL-001 JSON report from the debrief.")


def comparable(scenario, grade):
    # Replaying a local simulation observes it at a different time. Do not
    # strip event times or other timestamps that are part of the exercise.
    body = grade.copy()
    if scenario in ("s3-003", "trail-001"):
        body.pop("checked", None)
    if scenario == "s3-003" and isinstance(body.get("inventory"), dict):
        body["inventory"] = body["inventory"].copy()
        body["inventory"].pop("observed", None)
    return body


def compare_grade(record, result):
    saved = record.get("report")
    if not isinstance(saved, dict):
        raise ValueError("A saved grade is required for --compare. Download the JSON report after grading.")
    if (record.get("mode", "local") != "local" or record.get("live") is not None
            or record.get("console") is not None or saved.get("console") is not None):
        raise ValueError("Use a local practice report for --compare. Offline replay cannot verify AWS results.")
    expected = comparable(record["scenario"], result)
    actual = comparable(record["scenario"], saved)
    # JSON booleans must not compare equal to integer points or decisions.
    differences = sorted(key for key, value in expected.items()
                         if key not in actual or canonical(value) != canonical(actual[key]))
    if actual.keys() - expected.keys():
        differences.append("unexpected fields")
    return {"matches": not differences, "differences": differences}


def summary(scenario, result):
    iam = scenario == "iam-001"
    label = "Incident review" if iam else "Local replay"
    yield f"{scenario.upper()} | {label} | {result['score']}/100"
    for item in result["categories" if iam else "checks"]:
        detail = item["hint" if iam else "detail"]
        yield f"{item['name']} | {item['points']}/{item['max']} {detail}".rstrip()
    if "comparison" in result:
        changes = result["comparison"]["differences"]
        yield "Saved grade differs | " + ", ".join(changes) if changes else "Saved grade matches the local replay."
