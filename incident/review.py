"""Independent local report replay and optional comparison with the saved grade."""

from lab_json import canonical, read_json
from .answers import answer_changes


def read_report(path):
    # Match the browser's completion check even when a temporary file
    # already contains a complete JSON document.
    suffix = path.suffix.lower()
    if suffix in {".tmp", ".crdownload", ".part", ".partial", ".download"}:
        raise ValueError("Wait for the download to finish, then choose the completed JSON report.")
    if suffix in {".jsonl", ".ndjson"}:
        raise ValueError("This file is an event log. Choose Download report in the TRAIL-001 debrief.")
    return read_json(path)


def recalculate(record):
    scenario = record.get("scenario") if isinstance(record, dict) else None
    if scenario in ("iam-001", "s3-003", "trail-001", "kms-001"):
        # Browser recovery tasks lack the case identity needed to replay them.
        # In particular, never apply the legacy IAM seed fallback to a backup.
        if "action" in record:
            raise ValueError("This is an interrupted-work backup. Reopen the original attempt, "
                             "check your answers and download the JSON report from the debrief.")
        saved = record.get("report")
        if (record.get("mode", "local") != "local" or record.get("live") is not None
                or record.get("console") is not None
                or isinstance(saved, dict) and saved.get("console") is not None):
            raise ValueError("Choose a local practice report. Offline replay cannot verify AWS results.")
    if scenario == "kms-001":
        if record.get("schema") == "bluedamlab.kms.evidence.v1":
            raise ValueError("This is the original case file. Start it with demo --from-evidence. "
                             "Run Check grants, then choose Download report "
                             "in the KMS-001 debrief.")
        if "draft" in record and "schema" not in record and "report" not in record:
            raise ValueError("This is a grant plan. Continue with demo --from-draft. Run Check grants, then choose Download report "
                             "in the KMS-001 debrief.")
        from .kms import review
        return review(record)
    if scenario == "trail-001":
        if "draft" in record and "schema" not in record and "report" not in record:
            raise ValueError("This is a selector draft. Run Check coverage, then choose Download report "
                             "in the TRAIL-001 debrief.")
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
    if isinstance(record, dict) and {"policies", "assignments"} <= record.keys():
        raise ValueError("This is a policy export. In the IAM-001 debrief, open Export and print and choose Report.")
    raise ValueError("Choose an IAM-001, S3-003, TRAIL-001 or KMS-001 JSON report from the debrief.")


def comparable(scenario, grade):
    # Replaying a local simulation observes it at a different time. Do not
    # strip event times or other timestamps that are part of the exercise.
    body = grade.copy()
    if scenario in ("s3-003", "trail-001", "kms-001"):
        body.pop("checked", None)
    if scenario == "s3-003" and isinstance(body.get("inventory"), dict):
        body["inventory"] = body["inventory"].copy()
        body["inventory"].pop("observed", None)
    return body


def compare_grade(record, result):
    saved = record.get("report")
    if not isinstance(saved, dict):
        raise ValueError("A saved grade is required for --compare or --against. Download the JSON report after grading.")
    expected = comparable(record["scenario"], result)
    actual = comparable(record["scenario"], saved)
    # JSON booleans must not compare equal to integer points or decisions.
    differences = sorted(key for key, value in expected.items()
                         if key not in actual or canonical(value) != canonical(actual[key]))
    if actual.keys() - expected.keys():
        differences.append("unexpected fields")
    return {"matches": not differences, "differences": differences}


def coverage_changes(before, after):
    """Match the six audit duties across rotated event IDs, paths and order."""
    def outcomes(grade):
        for row in grade["results"]:
            event = row["event"]
            if row["expected"]:
                outcome = "recorded" if row["recorded"] else "missing"
            else:
                outcome = "overcollected" if row["recorded"] else "excluded"
            yield (event["actor"], event["eventName"]), outcome

    previous = dict(outcomes(before))
    return [{"actor": actor, "operation": operation, "before": previous[actor, operation], "after": outcome}
            for (actor, operation), outcome in outcomes(after) if previous[actor, operation] != outcome]


def key_usage_changes(before, after):
    """Pair receipts by duty. Batch-specific Part values and receipt IDs can change."""
    from .kms import DUTIES, GRANTS
    old, new = ({row["duty"]: row for row in g["results"]} for g in (before, after))
    changes = []
    for duty, label in DUTIES.items():
        a, b = old[duty], new[duty]
        if (a["outcome"], a["grants"]) == (b["outcome"], b["grants"]):
            continue
        changes.append(dict(label=label, expected=b["expected"], before=a["outcome"], after=b["outcome"],
                            previousGrants=[GRANTS[g] for g in a["grants"]],
                            currentGrants=[GRANTS[g] for g in b["grants"]]))
    return changes


def register_read(record, grade):
    """Explain the ordinary read using only replayed IDs and validated fixtures."""
    current = grade["inventory"]["current"]
    if not current:
        return None
    timeline = grade["inventory"]["timeline"]
    ref = next(row["matches"] for row in timeline if row["id"] == current)
    content = next(v["content"] for v in record["versions"] if v["ref"] == ref)
    differences = [key for key in ("release", "dock", "crates", "seal") if content[key] != record["receipt"][key]]
    return {"version": current, "matches": ref, "differences": differences}


def restart_limit(record):
    """Additional context required to turn a checked report into a new demo."""
    if record["scenario"] == "iam-001" and "seed" not in record:
        return "This IAM report has no shift seed. Choose a newer local JSON report."
    if record["scenario"] == "trail-001" and ("batch" not in record or record["batch"] >= 2**31 - 1):
        return "Choose a TRAIL report with a verification batch that can advance."
    if record["scenario"] == "kms-001" and record["batch"] >= 2**31 - 1:
        return "Choose a KMS report with a verification batch that can advance."
    return None


def point_rows(scenario, grade):
    iam = scenario == "iam-001"
    for item in grade["categories" if iam else "checks"]:
        yield dict(name=item["name"], points=item["points"], max=item["max"],
                   detail=item["hint" if iam else "detail"])


def key_observations(grade):
    """Explain the checked plan and changing labels from a fresh local replay."""
    from .kms import GRANTS, citation_note

    evidence = grade["evidence"]
    cited = evidence["selected"]
    citation = f"{cited['id']} · {cited['actor']} · {cited['outcome']}" if cited else "No receipt"
    selected = GRANTS.get(evidence["grant"], "None")
    yield f"{evidence['alias']} · Verification batch · {evidence['batch']}"
    yield f"Cited · {citation} · Selected grant · {selected}"
    if note := citation_note(grade):
        yield note

    # Use the full backup as the reference. Show the pairs that vary on each job.
    source = next(row["context"] for row in grade["results"] if row["duty"] == "full")
    labels = ", ".join(f"{k}={v}" for k, v in source.items())
    active = " + ".join(GRANTS[g] for g in evidence["active"]) or "None"
    yield f"Full backup · {labels} · Active grants · {active}"
    if "recovery" in evidence["active"]:
        pairs = ", ".join(f"{k}={v}" for k, v in source.items() if evidence[k.lower()])
        scope = evidence["match"].capitalize() + " · " + pairs if pairs else "Any context"
        yield f"Recovery · {scope}"

    for row in grade["results"]:
        context = row["context"]
        changed = [f"{k}={v}" for k, v in context.items() if source.get(k) != v]
        changed.extend(f"missing {k}={v}" for k, v in row["stored"].items() if k not in context)
        job = row["label"] + (f" ({', '.join(changed)})" if changed else "")
        grants = " + ".join(GRANTS[g] for g in row["grants"]) or "No matching grant"
        line = f"{row['id']} · {job} · {row['outcome']} · {grants}"
        if row["expected"] is None:
            line += " · Unscored retry"
        elif row["outcome"] != row["expected"]:
            line += f" · Expected {row['expected']}"
        yield line


def observations(record, grade):
    """Show the evidence behind the total using the recomputed result only."""
    scenario = record["scenario"]
    if scenario == "iam-001":
        from .iam import case_file
        case = case_file(record.get("seed", 0))
        for row in grade["checks"]:
            if not row["passed"]:
                role = case["roles"][row["role"]]
                duty = case["operations"][row["duty"]]["label"]
                yield f"{role} / {duty} · Expected {row['required']}, observed {row['observed']}. {row['evidence']}"
        if all(row["passed"] for row in grade["checks"]):
            yield "All four required duties work and both unexpected writes are blocked."
    elif scenario == "s3-003":
        current = register_read(record, grade)
        if current is None:
            yield "Dispatch has no current register to read."
        else:
            differences = current["differences"]
            finding = "Differs from receipt in " + ", ".join(differences) if differences else "Matches the receipt"
            yield f"Dispatch reads {current['version']} ({current['matches']}). {finding}."
        missing = [v["version"] for v in record["versions"] if v["ref"] not in grade["inventory"]["intact"]]
        if missing:
            yield "Missing originals · " + ", ".join(missing)
    elif scenario == "kms-001":
        yield from key_observations(grade)
    else:
        batch = record.get("batch") or "legacy"
        yield f"Verification batch · {batch}"
        for row in grade["results"]:
            if row["expected"] != row["recorded"]:
                event = row["event"]
                outcome = "Missing" if row["expected"] else "Collected outside the requirement"
                yield f"{event['eventID']} · {event['actor']} / {event['eventName']} · {outcome}"


def grade_evidence(record, grade):
    """Describe a recalculated result without sharing the submitted draft."""
    return dict(checks=list(point_rows(record["scenario"], grade)),
                observations=list(observations(record, grade)))


def review_download(record):
    """Explain one saved check without accepting its score or returning a draft."""
    grade = recalculate(record)
    if not isinstance(record.get("report"), dict):
        raise ValueError("Choose a JSON report downloaded after grading.")
    scenario = record["scenario"]
    comparison = compare_grade(record, grade)
    return dict(status="reviewed", scenario=scenario, comparison=comparison,
                score=grade["score"], passed=grade["passed"],
                **grade_evidence(record, grade),
                restartLimit=restart_limit(record) if comparison["matches"] else None)


def pair_review(baseline, current):
    """Compare the outcomes of two independently replayed local grades."""
    grades = []
    mismatches = {}
    for label, record in (("baseline", baseline), ("current", current)):
        try:
            grade = recalculate(record)
            comparison = compare_grade(record, grade)
        except ValueError as exc:
            raise ValueError(f"Cannot review the {label} report. {exc}") from exc
        if not comparison["matches"]:
            mismatches[label] = comparison["differences"]
        grades.append(grade)

    if mismatches:
        return {"status": "mismatch", "differences": mismatches}

    scenario = current["scenario"]
    if baseline["scenario"] != scenario:
        raise ValueError("Choose two reports from the same incident scenario.")

    def shift(record):
        return record["replay"]["seed"] if scenario == "s3-003" else record.get("seed")

    if shift(baseline) is None or shift(baseline) != shift(current):
        raise ValueError("Choose two reports with the same shift seed. Download both before restarting the lab.")

    before, after = grades
    group = "categories" if scenario == "iam-001" else "checks"
    previous = {row["name"]: row["points"] for row in before[group]}
    changes = [{"name": row["name"], "before": previous[row["name"]], "after": row["points"]}
               for row in after[group] if previous[row["name"]] != row["points"]]
    result = {"scenario": scenario, "status": "verified", "before": before["score"],
              "after": after["score"], "passed": after["passed"], "changes": changes,
              "edits": answer_changes(baseline, current)}
    if scenario == "s3-003":
        def originals(grade):
            return {v["id"] for v in grade["inventory"]["timeline"] if v["original"]}

        result["registers"] = [register_read(baseline, before), register_read(current, after)]
        result["onlyInBaseline"] = sorted(originals(before) - originals(after))
        result["onlyInCurrent"] = sorted(originals(after) - originals(before))
        result["dispatch"] = [next(c["passed"] for c in g["checks"] if c["name"] == "Dispatch reader")
                              for g in grades]
    elif scenario == "iam-001":
        previous = {(c["role"], c["duty"]): c for c in before["checks"]}
        result["access"] = []
        result["retained"] = []
        for row in after["checks"]:
            first = previous[row["role"], row["duty"]]
            duty = dict(role=row["role"], duty=row["duty"], required=row["required"])
            if first["observed"] != row["observed"]:
                result["access"].append(dict(duty, before=first["observed"], after=row["observed"]))
            elif row["observed"] == "allow" and set(first["after"]) != set(row["after"]):
                # Compare the grants after each submitted edit, not the starter policy.
                result["retained"].append(dict(duty, before=sorted(first["after"]), after=sorted(row["after"])))
    elif scenario == "kms-001":
        result["keyUsage"] = key_usage_changes(before, after)
        result["batches"] = [baseline["batch"], current["batch"]]
    else:
        result["coverage"] = coverage_changes(before, after)
        result["batches"] = [record.get("batch", 0) for record in (baseline, current)]
    return result


def pair_summary(result):
    if result["status"] == "mismatch":
        for label, fields in result["differences"].items():
            yield f"Saved {label} grade differs from replay | " + ", ".join(fields)
        yield "No score comparison. Check the reports and grader version."
        return
    yield f"{result['scenario'].upper()} | Both saved grades match local replay."
    yield (f"Baseline -> current | {result['before']}/100 -> {result['after']}/100 "
           f"({result['after'] - result['before']:+d})")
    yield "Current repair | " + ("Passed" if result["passed"] else "Needs work")
    if not result["changes"]:
        yield "No point changes."
    for row in result["changes"]:
        yield f"{row['name']} | {row['before']} -> {row['after']} points"
    if result["edits"]:
        yield "Submitted changes | Baseline -> current"
        for row in result["edits"]:
            yield f"{row['name']} | {row['before']} -> {row['after']}"
    else:
        yield "The submitted answers are the same."
    if "dispatch" in result:
        yield "Dispatch reader | " + " -> ".join("approved" if ok else "not approved" for ok in result["dispatch"])
        for label, item in zip(("Baseline", "Current"), result["registers"]):
            if item is None:
                yield f"{label} read | No current register"
            else:
                detail = ("Differs from receipt: " + ", ".join(item["differences"])
                          if item["differences"] else "Matches receipt")
                yield f"{label} read | {item['version']} ({item['matches']}) | {detail}"
        for label, key in (("baseline", "onlyInBaseline"), ("current", "onlyInCurrent")):
            if result[key]:
                yield f"Original version IDs only in {label} | " + ", ".join(result[key])
    for check in result.get("access", []):
        yield (f"{check['role']} / {check['duty']} | {check['before']} -> {check['after']} "
               f"(required: {check['required']})")
    for check in result.get("retained", []):
        reason = "must be denied" if check["required"] == "deny" else "required for service"
        yield (f"{check['role']} / {check['duty']} | Still allowed ({reason}) | "
               f"{' + '.join(check['before'])} -> {' + '.join(check['after'])}")
    if "batches" in result:
        yield "Verification batch | " + " -> ".join(str(n) if n else "legacy" for n in result["batches"])
        for row in result.get("coverage", []):
            yield f"{row['actor']} / {row['operation']} | {row['before']} -> {row['after']}"
        for row in result.get("keyUsage", []):
            previous = " + ".join(row["previousGrants"]) or "No grant"
            current = " + ".join(row["currentGrants"]) or "No grant"
            requirement = f"Expected {row['expected']}" if row["expected"] else "Unscored retry"
            yield (f"{row['label']} | {row['before']} ({previous}) -> {row['after']} ({current}) "
                   f"| {requirement}")


def summary(scenario, result):
    iam = scenario == "iam-001"
    label = "Incident review" if iam else "Local replay"
    yield f"{scenario.upper()} | {label} | {result['score']}/100"
    for item in point_rows(scenario, result):
        yield f"{item['name']} | {item['points']}/{item['max']} {item['detail']}".rstrip()
    if scenario == "kms-001":
        yield from key_observations(result)
    if "comparison" in result:
        changes = result["comparison"]["differences"]
        yield "Saved grade differs | " + ", ".join(changes) if changes else "Saved grade matches the local replay."
