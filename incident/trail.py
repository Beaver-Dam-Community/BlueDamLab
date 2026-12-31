"""Local audit reconciliation. The baseline, replay and grading inputs stay on the server."""
import json
from io import StringIO

from .batches import BatchStore

S3 = "arn:aws:s3:::"
DESKS = (("Claims", "claims"), ("Dispatch", "manifests"), ("Returns", "returns"))
CAUSES = {
    "read": "The selector misses object reads.",
    "write": "The selector misses object writes.",
    "path": "The selector covers only one subfolder.",
    "delivery": "The entire trail has stopped delivering records.",
}
RULES = ("management", "read", "write", "prefix")
# Legacy audit histories store points in this exact order.
POINTS = {
    "First missing record": 10,
    "Root cause": 10,
    "Management continuity": 10,
    "Production reads": 15,
    "Production writes": 15,
    "Archive boundary": 10,
    "Sandbox boundary": 10,
    "Future keys": 20,
}


def event(number, minute, operation, resource, actor):
    management = operation == "UpdateTrail"
    return dict(eventID=f"EV-{number:03}", eventTime=f"09:{minute:02}:00", eventName=operation,
                eventCategory="Management" if management else "Data", readOnly=operation == "GetObject",
                resourceARN=resource, actor=actor)


def case_file(seed, batch_number=1):
    if type(seed) is not int or not 0 <= seed < 2**31:
        raise ValueError("Invalid trail shift.")
    if type(batch_number) is not int or not 0 <= batch_number < 2**31:
        raise ValueError("Invalid verification batch.")
    desk, folder = DESKS[(seed // 3) % len(DESKS)]
    bucket = S3 + "bdl-" + desk.lower()
    target = f"{bucket}/{folder}/"
    sandbox = f"{bucket}-sandbox/{folder}/"
    archive = target[:-1] + "-archive/"
    cause = ("read", "write", "path")[seed % 3]
    starter = dict(management=True, read=cause != "read", write=cause != "write",
                   prefix=target + ("north/" if cause == "path" else ""))
    first = 100 + (seed // 9) % 700
    control = "trail/" + desk.lower() + "-review"

    def batch(offset, area, ticket, rotation=0):
        def row(index, op, path, actor):
            return event(first + offset + 6 * rotation + index, 4 + offset + index * 2, op, path, actor)
        # Vary the order of the three independent operations. Keep the review
        # before the signature and preserve the six coverage obligations.
        middle = [
            ("GetObject", archive + ticket, "Archivist"),
            ("PutObject", target + "north/" + ticket, "Intake"),
            ("GetObject", target + area + "/" + ticket, "Reviewer"),
        ]
        split = rotation % len(middle)
        return [
            row(0, "UpdateTrail", control, "Audit lead"),
            *(row(i, *args) for i, args in enumerate(middle[split:] + middle[:split], 1)),
            row(4, "PutObject", sandbox + ticket, "Test desk"),
            row(5, "PutObject", target + area + "/signed/" + ticket, "Reviewer"),
        ]

    number = 1000 + seed % 8000
    # Unnumbered legacy exports always used the first set of probes.
    rotation = max(0, batch_number - 1)
    areas = ("central", "east", "west", "coastal")
    return dict(desk=desk, target=target, starter=starter, cause=cause, archive=archive, sandbox=sandbox,
                source=batch(0, "south", f"{number}.json"),
                probes=batch(30, areas[rotation % len(areas)], f"{number + 1 + rotation}.json", rotation))


def blank(case):
    return dict(case["starter"], event="", cause="")


def validate(case, draft):
    if not isinstance(draft, dict) or draft.keys() != blank(case).keys():
        raise ValueError("Provide the audit findings and selector.")
    if any(type(draft[k]) is not bool for k in RULES[:3]):
        raise ValueError("Use true or false for each event switch.")
    prefix = draft["prefix"]
    if not isinstance(prefix, str) or len(prefix) > 200 or not prefix.isprintable():
        raise ValueError("Use up to 200 printable characters for the object prefix.")
    if draft["event"] not in [""] + [e["eventID"] for e in case["source"]] or draft["cause"] not in ["", *CAUSES]:
        raise ValueError("Choose a finding from this shift.")


def selection(rules, item):
    if item["eventCategory"] == "Management":
        return rules["management"], "Management writes on" if rules["management"] else "Management writes off"
    action = "read" if item["readOnly"] else "write"
    if not rules[action]:
        return False, f"Object {action}s off"
    if not rules["prefix"] or not item["resourceARN"].startswith(rules["prefix"]):
        return False, "Outside prefix"
    return True, "Prefix matched"


def replay(rules, source):
    # Model a local JSON Lines delivery, then inspect the resulting records.
    journal = StringIO()
    reasons = {}
    for item in source:
        selected, reason = selection(rules, item)
        reasons[item["eventID"]] = reason
        if selected:
            journal.write(json.dumps(item) + "\n")
    journal.seek(0)
    records = [json.loads(line) for line in journal]
    return [dict(event=item, recorded=item in records, reason=reasons[item["eventID"]]) for item in source]


def required(case, item):
    return item["eventCategory"] == "Management" or item["resourceARN"].startswith(case["target"])


def scope_hint(prefix, target):
    if not prefix:
        return "The prefix is empty. Enter the approved object ARN to collect data events."
    if prefix != prefix.strip() or "*" in prefix:
        return "Spaces and asterisks match literally. Use the approved path without extra characters."
    if prefix.casefold() == target.casefold():
        return "The path is case-sensitive. Compare uppercase and lowercase letters with the approved ARN."
    if prefix == target[:-1]:
        return "The missing trailing slash also admits sibling folders. End the folder name with / to exclude them."
    if target.startswith(prefix):
        return "The prefix is too broad. Include the full bucket and approved folder to exclude unrelated keys."
    if prefix.startswith(target):
        return "The prefix is too narrow. Stop at the approved folder so new subfolders are included."
    return "This path does not match the approved folder. Compare the bucket, folder name and letter case."


def finding_hint(case, baseline, chosen):
    row = next((r for r in baseline if r["event"]["eventID"] == chosen), None)
    if not row:
        return "Select the earliest skipped receipt that the audit lead requires."
    if row["recorded"]:
        return f"{chosen} already reached the log. Filter the receipts by Skipped."
    if not required(case, row["event"]):
        return f"{chosen} falls outside the approved folder. This omission is intentional."
    return f"{chosen} is a genuine gap. Look for an earlier missing receipt inside the approved folder."


def evaluate(seed, draft, batch_number=1):
    case = case_file(seed, batch_number)
    validate(case, draft)
    baseline = replay(case["starter"], case["source"])
    missing = next(r["event"]["eventID"] for r in baseline if required(case, r["event"]) and not r["recorded"])
    results = replay(draft, case["probes"])
    for row in results:
        row["expected"] = required(case, row["event"])

    def matches(operation, target):
        rows = [r for r in results if r["event"]["eventName"] == operation
                and r["event"]["resourceARN"].startswith(target)]
        return bool(rows) and all(r["expected"] == r["recorded"] for r in rows)

    checks = []

    def check(title, passed, success, hint):
        weight = POINTS[title]
        checks.append(dict(name=title, passed=passed, points=weight if passed else 0, max=weight,
                           detail=success if passed else hint))

    finding = "Compare the original log in time order. Exclude archive and sandbox activity."
    diagnosis = "Compare the missing operations and their folders with the original selector."
    if batch_number:
        finding = finding_hint(case, baseline, draft["event"])
        if draft["cause"] == "delivery":
            diagnosis = "UpdateTrail reached the original log. Compare missing object operations with the selector."
        elif case["cause"] == "path":
            diagnosis = "Both object switches are on. Compare the folders of recorded and skipped production events."
        else:
            diagnosis = "The original folder matches the request. Compare GetObject and PutObject with the two switches."
    check("First missing record", draft["event"] == missing, f"{missing} is the earliest required gap.", finding)
    check("Root cause", draft["cause"] == case["cause"], CAUSES[case["cause"]], diagnosis)
    check("Management continuity", matches("UpdateTrail", "trail/"),
          "The configuration change arrived.", "Keep the trail configuration change observable.")
    reads = "Check object reads and the new folder in the verification batch."
    writes = "Check writes in the intake and signed subfolders."
    archive = "A similarly named folder shares the beginning of the path. Check the trailing slash."
    future = "A sample can pass while tomorrow's files fall outside the selector. Match the whole approved folder, including its final slash."
    # Keep the exact explanations in previously exported unnumbered grades.
    if batch_number:
        future = scope_hint(draft["prefix"], case["target"])
        reads = ("Check the reviewer's folder against the prefix." if draft["read"]
                 else "Object reads are off. Enable them to record GetObject.")
        writes = ("Compare the intake and signed paths with your prefix." if draft["write"]
                  else "Object writes are off. Enable them to record PutObject.")
        if draft["prefix"] != case["target"][:-1]:
            archive = "The archive read was collected. Limit the prefix to the approved production folder."
    check("Production reads", matches("GetObject", case["target"]),
          "The new reviewer's read arrived.", reads)
    check("Production writes", matches("PutObject", case["target"]),
          "Both new writes arrived.", writes)
    check("Archive boundary", matches("GetObject", case["archive"]),
          "The archive read stayed out.", archive)
    check("Sandbox boundary", matches("PutObject", case["sandbox"]),
          "The sandbox write stayed out.", "Compare the complete production and sandbox bucket names.")
    check("Future keys", draft["prefix"] == case["target"],
          "This literal prefix covers the entire approved folder and nothing outside it.",
          future)
    score = sum(c["points"] for c in checks)
    return dict(score=score, passed=score == 100, checks=checks, results=results)


def review(record):
    schema = record.get("schema")
    if schema not in ("bluedamlab.trail.v1", "bluedamlab.trail.v2") or record.get("mode") != "local":
        raise ValueError("Select a TRAIL-001 local grade report.")
    if schema == "bluedamlab.trail.v1" and "batch" not in record:
        return evaluate(record.get("seed"), record.get("draft"), 0)
    batch = record.get("batch")
    if type(batch) is not int or batch < 1:
        raise ValueError("Choose a report with a valid verification batch.")
    return evaluate(record.get("seed"), record.get("draft"), batch)


class Trail(BatchStore):
    scenario = "trail-001"
    schema = "bluedamlab.trail.v2"
    maxima = tuple(POINTS.values())
    make_case = staticmethod(case_file)
    make_draft = staticmethod(blank)
    validate = staticmethod(validate)
    evaluate = staticmethod(evaluate)

    @staticmethod
    def view(state):
        case = case_file(state["seed"])
        return dict(state, desk=case["desk"], target=case["target"], starter=case["starter"], causes=CAUSES,
                    baseline=replay(case["starter"], case["source"]), preview=replay(state["draft"], case["source"]))
