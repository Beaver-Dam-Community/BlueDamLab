"""Local audit reconciliation. The baseline, replay and grading inputs stay on the server."""
import json
import secrets
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from io import StringIO

from .store import Conflict, verify_report

S3 = "arn:aws:s3:::"
DESKS = (("Claims", "claims"), ("Dispatch", "manifests"), ("Returns", "returns"))
CAUSES = {
    "read": "The selector misses object reads.",
    "write": "The selector misses object writes.",
    "path": "The selector covers only one subfolder.",
    "delivery": "The entire trail has stopped delivering records.",
}
RULES = ("management", "read", "write", "prefix")


def event(number, minute, operation, resource, actor):
    management = operation == "UpdateTrail"
    return dict(eventID=f"EV-{number:03}", eventTime=f"09:{minute:02}:00", eventName=operation,
                eventCategory="Management" if management else "Data", readOnly=operation == "GetObject",
                resourceARN=resource, actor=actor)


def case_file(seed):
    if type(seed) is not int or not 0 <= seed < 2**31:
        raise ValueError("Invalid trail shift.")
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

    def batch(offset, area, ticket):
        def row(index, op, path, actor):
            return event(first + offset + index, 4 + offset + index * 2, op, path, actor)
        return [
            row(0, "UpdateTrail", control, "Audit lead"),
            row(1, "GetObject", archive + ticket, "Archivist"),
            row(2, "PutObject", target + "north/" + ticket, "Intake"),
            row(3, "GetObject", target + area + "/" + ticket, "Reviewer"),
            row(4, "PutObject", sandbox + ticket, "Test desk"),
            row(5, "PutObject", target + area + "/signed/" + ticket, "Reviewer"),
        ]

    number = 1000 + seed % 8000
    return dict(desk=desk, target=target, starter=starter, cause=cause, archive=archive, sandbox=sandbox,
                source=batch(0, "south", f"{number}.json"),
                probes=batch(30, "central", f"{number + 1}.json"))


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


def evaluate(seed, draft):
    case = case_file(seed)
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

    def check(title, weight, passed, success, hint):
        checks.append(dict(name=title, passed=passed, points=weight if passed else 0, max=weight,
                           detail=success if passed else hint))

    check("First missing record", 10, draft["event"] == missing,
          f"{missing} is the earliest required gap.", "Compare the original log in time order. Exclude archive and sandbox activity.")
    check("Root cause", 10, draft["cause"] == case["cause"], CAUSES[case["cause"]],
          "Compare the missing operations and their folders with the original selector.")
    check("Management continuity", 10, matches("UpdateTrail", "trail/"),
          "The configuration change arrived.", "Keep the trail configuration change observable.")
    check("Production reads", 15, matches("GetObject", case["target"]),
          "The new reviewer's read arrived.", "Check object reads and the new folder in the verification batch.")
    check("Production writes", 15, matches("PutObject", case["target"]),
          "Both new writes arrived.", "Check writes in the intake and signed subfolders.")
    check("Archive boundary", 10, matches("GetObject", case["archive"]),
          "The archive read stayed out.", "A similarly named folder shares the beginning of the path. Check the trailing slash.")
    check("Sandbox boundary", 10, matches("PutObject", case["sandbox"]),
          "The sandbox write stayed out.", "Compare the complete production and sandbox bucket names.")
    check("Future keys", 20, draft["prefix"] == case["target"],
          "This literal prefix covers the entire approved folder and nothing outside it.",
          "A sample can pass while tomorrow's files fall outside the selector. Match the whole approved folder, including its final slash.")
    score = sum(c["points"] for c in checks)
    return dict(score=score, passed=score == 100, checks=checks, results=results)


def review(record):
    if record.get("schema") != "bluedamlab.trail.v1" or record.get("mode") != "local":
        raise ValueError("Select a TRAIL-001 local grade report.")
    return evaluate(record.get("seed"), record.get("draft"))


class Trail:
    def __init__(self, root, *, demo=False):
        root.mkdir(parents=True, exist_ok=True)
        self.db = root / "trail-001.local.sqlite3"
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS shifts (id INTEGER PRIMARY KEY, data TEXT NOT NULL)")
            db.execute("BEGIN IMMEDIATE")
            if not db.execute("SELECT 1 FROM shifts LIMIT 1").fetchone():
                self._start(db, 1, 0 if demo else secrets.randbelow(2**31))

    @staticmethod
    def _start(db, attempt, seed):
        state = dict(attempt=attempt, revision=0, seed=seed, history=[], report=None, draft=blank(case_file(seed)))
        db.execute("INSERT INTO shifts VALUES (?, ?)", (attempt, json.dumps(state)))
        return state

    @staticmethod
    def _read(db):
        return json.loads(db.execute("SELECT data FROM shifts ORDER BY id DESC LIMIT 1").fetchone()[0])

    def state(self):
        with closing(sqlite3.connect(self.db)) as db:
            state = self._read(db)
        if state["report"] is not None:
            expected = evaluate(state["seed"], state["draft"])
            expected["checked"] = state["history"][-1]["checked"] if state["history"] else None
            return verify_report(state, expected)
        return state

    @staticmethod
    def view(state):
        case = case_file(state["seed"])
        return dict(state, desk=case["desk"], target=case["target"], starter=case["starter"], causes=CAUSES,
                    baseline=replay(case["starter"], case["source"]), preview=replay(state["draft"], case["source"]))

    def action(self, payload):
        if not isinstance(payload, dict) or payload.keys() != {"action", "attempt", "revision", "draft"}:
            raise ValueError("Provide a trail action, attempt, revision and draft.")
        action = payload["action"]
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            state = self._read(db)
            if any(type(payload[k]) is not int or payload[k] != state[k] for k in ("attempt", "revision")):
                raise Conflict("Another tab changed this attempt. Download your draft or reload the latest version.")
            if action == "restart" and payload["draft"] is None:
                seed = secrets.randbelow(2**31 - 3) // 3 * 3 + (state["seed"] + 1) % 3
                return self.view(self._start(db, state["attempt"] + 1, seed))
            if action not in ("save", "grade"):
                raise ValueError("Choose save, grade or a confirmed restart.")
            draft = payload["draft"]
            validate(case_file(state["seed"]), draft)
            if action == "save" and draft == state["draft"]:
                return self.view(state)
            state.update(draft=draft, revision=state["revision"] + 1, report=None)
            if action == "grade":
                report = evaluate(state["seed"], draft)
                checked = datetime.now(timezone.utc).isoformat(timespec="seconds")
                state["history"].append(dict(score=report["score"], checked=checked,
                                             points=[c["points"] for c in report["checks"]]))
                state["report"] = dict(report, checked=checked)
            db.execute("UPDATE shifts SET data=? WHERE id=?", (json.dumps(state), state["attempt"]))
            return self.view(state)
