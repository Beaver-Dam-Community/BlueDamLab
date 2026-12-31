"""S3-003. The same receipt and version checks drive local and console practice."""
import hashlib
import json
import secrets
import sqlite3
import time
from contextlib import closing
from datetime import datetime, timezone
from itertools import permutations

from .history import PriorChecks, current_submission_matches, record_grade, restore_positions
from .store import Conflict, attempt_row, local_history, read_database, restore_grade_fields, saved_record, verify_report
from .console import operation_lock

KEY = "register.json"
OTHER = "status.json"
STATUS = b'{"service":"dispatch","state":"online"}\n'
# Legacy workspaces stored only a seed in [0, 1_000_000). Never reinterpret
# those bytes: AWS cleanup compares every version against its original fixture.
ROTATING = 1_000_000
# The first two generations have live, versioned objects. Keep their exact
# contents and event order when reopening a workspace or validating cleanup.
FOLLOW_UP = ROTATING + 1_000_000_000
REFS = ("r01", "r02", "r03")
ORDERS = tuple(permutations(REFS))
EVENT_IDS = ("CT-02", "EV-002", "EV-003", "EV-004")
POINTS = {
    "Incident evidence": 10,
    "Recovery source": 10,
    "Approved contents": 30,
    "New current version": 10,
    "Evidence intact": 20,
    "Neighboring object": 10,
    "Dispatch reader": 10,
}


def timestamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def encode(record):
    return json.dumps(record, indent=2).encode("ascii") + b"\n"


def variation(seed, label):
    # Stable across Python versions. Keep evidence independent of the visible seal number.
    return hashlib.sha256(f"s3-003/v2/{label}/{seed}".encode()).digest()


def layout(seed):
    """Map saves in chronological order to evidence IDs and a follow-up flag."""
    if seed < FOLLOW_UP:
        return REFS, False
    order, follow = variation(seed, "timeline")[:2]
    return ORDERS[order % len(ORDERS)], bool(follow % 2)


def fixture(seed):
    seal = f"NL-{1000 + seed % 9000}"
    if seed < ROTATING:
        dock = ["East", "West", "North"][seed % 3]
        crates = 12 + seed % 15
        receipt = {"release": "REL-204", "dock": dock, "crates": crates, "seal": seal}
        versions = [dict(receipt, crates=crates - 2), receipt, dict(receipt, dock="South")]
    else:
        position, change, alternate, destination, quantity, shift, direction = variation(seed, "files")[:7]
        docks = ("East", "North", "West", "South")
        index = destination % len(docks)
        receipt = {"release": "REL-204", "dock": docks[index], "crates": 12 + quantity % 15, "seal": seal}
        fields = ("dock", "crates", "seal")
        changes = (docks[(index + 1 + shift % 3) % 4],
                   receipt["crates"] + (-2 if direction % 2 else 2),
                   f"NL-{1000 + (seed + 17) % 9000}")
        fault = change % 3
        draft = (fault + 1 + alternate % 2) % 3
        incident = dict(receipt, **{fields[fault]: changes[fault]})
        if layout(seed)[1]:
            # A later edit carries forward the original error and introduces a second one.
            versions = [receipt, incident, dict(incident, **{fields[draft]: changes[draft]})]
        else:
            versions = [receipt, receipt, incident]
            versions[position % 2] = dict(receipt, **{fields[draft]: changes[draft]})
    return receipt, [encode(v) for v in versions]


def trail(seed):
    owner, operator = "Access owner", "Release operator"
    if seed < ROTATING:
        return "08:49", [
            ("CT-02", "07:42:38", owner, KEY, "r01"),
            ("EV-002", "08:42:00", operator, "release.json", "p02"),
            ("EV-003", "08:48:00", owner, KEY, "r02"),
            ("EV-004", "08:51:00", operator, KEY, "r03"),
        ]
    approval, lag, unrelated, rotation, actor = variation(seed, "events")[:5]
    minute = 30 + approval % 19
    delay = 1 + lag % 5
    other = (-5, 6)[unrelated % 2]
    shift = rotation % len(EVENT_IDS)
    ids = EVENT_IDS[shift:] + EVENT_IDS[:shift]
    actors = (owner, operator) if actor % 2 else (operator, owner)
    refs, follow = layout(seed)
    offsets = (-10, delay, 7) if follow else (-10, -2, delay)
    rows = [(offset, actors[i % 2], KEY, ref) for i, (offset, ref) in enumerate(zip(offsets, refs))]
    rows.append((other, actors[1], "release.json", "p02"))
    return f"08:{minute:02}", [
        (event, f"08:{minute + offset:02}:00", actor, key, ref)
        for event, (offset, actor, key, ref) in zip(ids, sorted(rows))
    ]


def initial(aws, attempt=1, *, demo=False, local_seed=None):
    # The recorded demo has two saves after approval. Use the ordinary generator
    # and grader, with a repeatable first shift only in the disposable workspace.
    if (demo or local_seed is not None) and aws:
        raise ValueError("Demo practice is offline only.")
    seed = local_seed
    if seed is None:
        seed = FOLLOW_UP + 17 if demo else FOLLOW_UP + secrets.randbelow(1_000_000_000)
    return dict(attempt=attempt, seed=seed, revision=0, choice="", event="", history=[], report=None,
                env={"phase": "idle" if aws else "local"}, copies=[], removed=[],
                originals=[] if aws else ["local-" + ref for ref in layout(seed)[0]],
                sibling="" if aws else "local-status")


def local_snapshot(state):
    _, documents = fixture(state["seed"])
    rows = [(version, documents[i]) for i, version in enumerate(state["originals"])]
    rows.extend((f"local-copy-{i + 1}", documents[source]) for i, source in enumerate(state["copies"]))
    records = {version: body for version, body in rows if version not in state["removed"]}
    latest = next(reversed(records), "")
    return dict(records=records, current=latest, reader=records.get(latest), status=STATUS,
                sibling=state["sibling"], status_count=1, markers=0, versioning=True)


def replay_inputs(replay):
    """Rebuild only the simulated version state from validated local evidence."""
    fields = ("seed", "copies", "removed", "event", "choice")
    values = {key: replay[key] for key in fields}
    originals = ["local-" + ref for ref in layout(values["seed"])[0]]
    return dict(values, originals=originals, sibling="local-status")


def review(record):
    """Rebuild every simulated object from the fixture, ignoring exported scores."""
    if (record.get("scenario") != "s3-003" or record.get("schema") != "bluedamlab.s3.v1"
            or record.get("mode") != "local"):
        raise ValueError("Choose a new S3-003 local JSON report with replay data.")
    replay = record.get("replay")
    if not isinstance(replay, dict) or set(replay) != {"seed", "copies", "removed", "choice", "event"}:
        raise ValueError("Incomplete S3 recovery evidence.")
    state = _validated_replay(replay)
    seed = state["seed"]
    receipt, docs = fixture(seed)
    signed, events = trail(seed)
    versions = [dict(ref=v[6:], version=v, content=json.loads(d)) for v, d in zip(state["originals"], docs)]
    if (record.get("receipt") != receipt or record.get("signed") != signed
            or record.get("events") != [list(row) for row in events] or record.get("versions") != versions):
        raise ValueError("The receipt or original evidence does not match this shift.")
    return evaluate(state, local_snapshot(state))


def _validated_replay(replay):
    seed, copies, removed = replay["seed"], replay["copies"], replay["removed"]
    if (type(seed) is not int or not 0 <= seed < FOLLOW_UP + 1_000_000_000
            or not isinstance(copies, list) or len(copies) > 40
            or any(type(i) is not int or i not in range(3) for i in copies)
            or replay["choice"] not in ("", *REFS) or replay["event"] not in ("", *EVENT_IDS)):
        raise ValueError("Invalid S3 recovery evidence.")
    state = replay_inputs(replay)
    originals = state["originals"]
    ids = originals + [f"local-copy-{i + 1}" for i in range(len(copies))]
    if (not isinstance(removed, list) or len(removed) > len(ids)
            or any(item not in ids for item in removed) or len(set(removed)) != len(removed)):
        raise ValueError("Invalid removed version list.")
    return state


def inventory(state, snap):
    """Only expose version metadata and matches to known training bytes."""
    _, documents = fixture(state["seed"])
    refs, _ = layout(state["seed"])
    baseline = state["originals"]
    records = snap["records"]
    changes = snap.get("changes", {})
    rows = []
    for version in changes or records:
        body = records[version]
        match = refs[documents.index(body)] if body in documents else None
        original = refs[baseline.index(version)] if version in baseline else None
        rows.append(dict(id=version, original=original, matches=match, modified=changes.get(version)))
    return dict(observed=timestamp(), timeline=rows, current=snap["current"],
                markers=snap["markers"], versioning=snap["versioning"],
                intact=[refs[i] for i, v in enumerate(baseline) if records.get(v) == documents[i]],
                statusIntact=snap["sibling"] == state["sibling"] and snap["status"] == STATUS
                and snap["status_count"] == 1)


def evaluate(state, snapshot):
    receipt, originals = fixture(state["seed"])
    baseline = state["originals"]
    if len(baseline) != 3 or len(set(baseline)) != 3 or not state["sibling"]:
        raise ValueError("The original evidence is incomplete. No score issued.")
    records = snapshot["records"]
    current = snapshot["current"]
    body = records.get(current)
    observed = inventory(state, snapshot)
    preserved = len(observed["intact"]) == len(baseline)
    approved = encode(receipt)
    refs, _ = layout(state["seed"])
    source = refs[originals.index(approved)]
    signed, events = trail(state["seed"])
    incident = next(event for event, saved, _, key, ref in events
                    if key == KEY and saved > signed + ":00" and originals[refs.index(ref)] != approved)
    checks = []

    def add(label, passed, success, failure):
        points = POINTS[label]
        checks.append(dict(name=label, points=points if passed else 0, max=points,
                           passed=bool(passed), detail=success if passed else failure))

    add("Incident evidence", state["event"] == incident, "You identified the first incorrect save after approval.",
        "Find the first register save after approval that differs from the receipt. Later edits may repeat the error.")
    add("Recovery source", state["choice"] == source, "The selected revision matches the release receipt.",
        "Check the crate count, dock and seal against the signed receipt.")
    add("Approved contents", body == approved, "Current bytes match the approved register.",
        "The current register differs from the approved file. Restore the exact bytes, including formatting.")
    add("New current version", current in records and current not in baseline,
        "A separate version is current.", "Restore by making a new version. Keep every original.")
    add("Evidence intact", preserved and snapshot["markers"] == 0 and snapshot["versioning"],
        "All original IDs and bytes remain intact. Versioning is on and there are no delete markers.",
        "Check original version IDs, delete markers and versioning. A lost original ID requires a new attempt.")
    add("Neighboring object", observed["statusIntact"],
        "status.json retains the original ID and contents.", "The status object changed or disappeared.")
    add("Dispatch reader", body == approved and snapshot["reader"] == approved,
        "An ordinary read returns the approved register.",
        "The dispatch reader must retrieve the approved register without specifying a version.")
    score = sum(c["points"] for c in checks)
    return dict(score=score, passed=score == 100, checks=checks, checked=observed["observed"], inventory=observed,
                current=current, versions=len(records), markers=snapshot["markers"],
                evidence={"event": state["event"], "choice": state["choice"]})


def public(state, aws):
    receipt, docs = fixture(state["seed"])
    env = state["env"]
    view = {k: state[k] for k in ("attempt", "revision", "choice", "event", "history", "report")}
    signed, events = trail(state["seed"])
    view.update(receipt=receipt, signed=signed, events=events, mode="aws" if aws else "local", env={
        k: env[k] for k in ("phase", "bucket", "region", "readyAt", "message", "ended", "cleanup") if k in env
    })
    if aws:
        view["env"]["region"] = aws[1]
        if env["phase"] in ("warming", "ready"):
            view["env"]["account"] = env["account"]
    refs, _ = layout(state["seed"])
    view["versions"] = [dict(ref=refs[i], content=json.loads(d),
                             version=state["originals"][i] if i < len(state["originals"]) else "")
                        for i, d in enumerate(docs)]
    if not aws:
        view["replay"] = {k: state[k] for k in ("seed", "copies", "removed", "choice", "event")}
        snap = local_snapshot(state)
        view["observation"] = inventory(state, snap)
        view["objects"] = [dict(version=k, content=json.loads(v), current=k == snap["current"])
                           for k, v in reversed(list(snap["records"].items()))]
        view["objects"].append(dict(version=state["sibling"], content=json.loads(STATUS),
                                    current=True, sibling=True))
        return local_history(view, maxima=POINTS)
    return view


class Recovery:
    def __init__(self, root, aws=None, *, demo=False, replay=None, initialize=True):
        if replay is not None and (not demo or aws):
            raise ValueError("Reopen a recovery report in an offline demo.")
        self.aws = aws
        self.prior = PriorChecks("s3-003") if not aws else None
        self.db = root / ("s3-003.aws.sqlite3" if aws else "s3-003.local.sqlite3")
        if not initialize:
            return
        root.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS runs (id INTEGER PRIMARY KEY, data TEXT NOT NULL)")
            first = initial(aws, demo=demo)
            if replay is not None:
                first.update(replay_inputs(replay))
            db.execute("INSERT OR IGNORE INTO runs VALUES (1,?)", (json.dumps(first),))

    def _read(self, db, *, number=None):
        row, raw = attempt_row(db, "SELECT id, data FROM runs", number=number)
        if self.aws:
            return json.loads(raw)
        with saved_record(raw, row_id=row) as state:
            expected = _validated_replay(state)
            if state["env"]["phase"] != "local" or any(
                    state[key] != expected[key] for key in ("originals", "sibling")):
                raise ValueError("The saved version list does not match this shift.")
            return restore_positions(db, restore_grade_fields(state))

    def view(self):
        with closing(read_database(self.db)) as db:
            db.execute("BEGIN")
            state = self._read(db)
            matches = self.aws or current_submission_matches(db, "s3-003", state)
            if self.prior:
                state = self.prior.verified(db, state)
        view = public(state, self.aws)
        if not matches:
            return dict(view, report=None, history=[], needsReview=True)
        if not self.aws and view["report"] is not None:
            expected = evaluate(state, local_snapshot(state))
            # Reuse the original observation time, never the time of this replay.
            checked = view["history"][-1]["checked"]
            expected["checked"] = expected["inventory"]["observed"] = checked
            return verify_report(view, expected)
        return view

    def action(self, payload, *, same_shift=False):
        if same_shift and self.aws:
            raise ValueError("Repeating a shift is available only in local practice.")
        try:
            with operation_lock(self.db.with_suffix(".lock")):
                return self._apply(payload, same_shift=same_shift)
        except (ValueError, Conflict):
            raise
        except ImportError:
            raise ValueError("Install requirements-aws.txt in the lab server environment.") from None
        except Exception:
            raise ValueError("Recovery unavailable. Check the workspace, training profile, region and bucket. "
                             "No score issued.") from None

    def _apply(self, payload, *, same_shift=False):
        if not isinstance(payload, dict) or set(payload) != {"attempt", "revision", "action", "value"}:
            raise ValueError("Invalid recovery request.")
        action, value = payload["action"], payload["value"]
        if not isinstance(action, str) or not isinstance(value, str):
            raise ValueError("Invalid recovery action.")
        # One operation across localhost servers. Preserve a recovery checkpoint before AWS writes.
        with closing(sqlite3.connect(self.db, timeout=0)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            state = self._read(db)
            if any(type(payload[k]) is not int or state[k] != payload[k] for k in ("revision", "attempt")):
                raise Conflict("This attempt changed. Reload before continuing.")
            env = state["env"]
            phase = env["phase"]
            if action == "restart" and value == "confirm" and phase in ("local", "deleted", "idle"):
                state = initial(self.aws, state["attempt"] + 1, local_seed=state["seed"] if same_shift else None)
                db.execute("INSERT INTO runs VALUES (?,?)", (state["attempt"], json.dumps(state)))
                return public(state, self.aws)
            # Preserve the last detailed grade from older workspaces before an edit clears it.
            history, last = state["history"], state["report"]
            if (action in ("choose", "cite", "copy", "remove", "grade") and history
                    and isinstance(history[-1], dict) and "points" not in history[-1]
                    and isinstance(last, dict) and last.get("checked") == history[-1].get("checked")
                    and isinstance(last.get("checks"), list)
                    and all(isinstance(c, dict) and isinstance(c.get("name"), str) and "points" in c
                            for c in last["checks"])):
                history[-1]["points"] = {c["name"]: c["points"] for c in last["checks"]}
            if action == "choose" and value in REFS and phase != "deleted":
                state["choice"] = value
            elif action == "cite" and value in EVENT_IDS and phase != "deleted":
                state["event"] = value
            elif action in ("copy", "remove") and phase == "local" and value in local_snapshot(state)["records"]:
                if action == "copy":
                    if len(state["copies"]) >= 40:
                        raise ValueError("Start a fresh attempt after 40 copies.")
                    source = local_snapshot(state)["records"][value]
                    state["copies"].append(fixture(state["seed"])[1].index(source))
                else:
                    state["removed"].append(value)
            elif self.aws and action == "refresh" and not value and phase == "ready":
                from .recovery_aws import Storage
                snapshot = Storage(self.aws, env).snapshot(check_reader=False)
                # No revision bump, score, history entry or persisted preview.
                return dict(public(state, self.aws), observation=inventory(state, snapshot))
            elif action == "grade" and value == "" and phase in ("ready", "local"):
                if self.aws:
                    from .recovery_aws import Storage
                    snapshot = Storage(self.aws, env).snapshot()
                else:
                    snapshot = local_snapshot(state)
                report = evaluate(state, snapshot)
                state["report"] = report
                history.append({"score": report["score"], "checked": report["checked"],
                                "points": {c["name"]: c["points"] for c in report["checks"]}})
                if not self.aws:
                    history[-1]["revision"] = state["revision"] + 1
            elif self.aws and action == "preflight" and phase in ("idle", "warming", "ready") and not value:
                from .recovery_aws import Storage
                account = Storage(self.aws, env).preflight()
                return dict(public(state, self.aws), verifiedAccount=account)
            elif self.aws and (action == "deploy" or (action in ("seed", "end") and value == "confirm")):
                from .recovery_aws import Storage
                if (action == "deploy" and phase != "idle" or
                        action == "end" and phase not in ("warming", "ready", "attention") or
                        action == "seed" and (phase != "warming" or time.time() < env["readyAt"])):
                    raise ValueError("Check the current bucket state before continuing.")
                storage = Storage(self.aws, env)
                if action == "deploy" and (value != "confirm:" + storage.account or
                                           storage.preflight() != storage.account):
                    raise ValueError("Check AWS access and confirm the current training account before deployment.")
                try:
                    if action == "deploy":
                        def checkpoint():
                            state["revision"] += 1
                            db.execute("UPDATE runs SET data=? WHERE id=?",
                                       (json.dumps(state), state["attempt"]))
                            db.commit()
                            db.execute("BEGIN IMMEDIATE")

                        storage.deploy(checkpoint)
                    elif action == "seed":
                        storage.seed(state)
                    else:
                        storage.end(state)
                    env.pop("message", None)
                except Exception as error:
                    retry = action == "deploy" and env.get("phase") == "idle"
                    env.update(phase="idle" if retry else "attention", message=str(error) if isinstance(error, ValueError)
                               else "AWS did not confirm the operation. Inspect the training bucket before retrying cleanup.")
            else:
                raise ValueError("This action is unavailable in the current recovery session.")
            if action in ("choose", "cite", "copy", "remove"):
                state["report"] = None
            state["revision"] += 1
            db.execute("UPDATE runs SET data=? WHERE id=?", (json.dumps(state), state["attempt"]))
            view = public(self.prior.verified(db, state) if self.prior else state, self.aws)
            if not self.aws and action == "grade":
                keys = ("attempt", "revision", "receipt", "signed", "events", "versions", "replay", "report")
                record_grade(db, dict(scenario="s3-003", schema="bluedamlab.s3.v1", mode="local",
                                      **{k: view[k] for k in keys}))
            return view
