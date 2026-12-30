"""Workspace-local drafts with optimistic concurrency and immutable validation history."""

import json
import secrets
from functools import lru_cache
import sqlite3
from contextlib import closing

from . import iam


class Conflict(Exception):
    pass


def verify_report(state, expected, *, newest_first=False):
    """Reject a stale current grade without replacing a learner's data on read."""
    saved = state["report"]
    history = state["history"]
    latest = history[0 if newest_first else -1] if history else {}
    same_revision = latest.get("revision", state["revision"]) == state["revision"]
    points = None
    if not newest_first and "points" in latest:
        points = {check["name"]: check["points"] for check in expected["checks"]}
        if isinstance(latest["points"], list):
            points = list(points.values())
    if (same_revision and latest.get("score") == expected["score"] and latest.get("points") == points
            and json.dumps(saved, sort_keys=True) == json.dumps(expected, sort_keys=True)):
        return state
    # Keep immutable history on disk. Do not present a disputed grade as the
    # baseline for a comparison in this view.
    return dict(state, report=None, needsReview=True, history=[], **({"previous": None} if newest_first else {}))


class Workspace:
    def __init__(self, root, *, seed=0):
        self.db = root / "iam-001.incident.sqlite3"
        self.seed = seed
        self.case_for = lru_cache(maxsize=4)(iam.case_file)
        root.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS attempt (
                id INTEGER PRIMARY KEY, revision INTEGER NOT NULL, draft TEXT NOT NULL,
                submitted INTEGER NOT NULL DEFAULT 0)""")
            db.execute("""CREATE TABLE IF NOT EXISTS validation (
                attempt INTEGER NOT NULL, revision INTEGER NOT NULL, draft TEXT NOT NULL,
                report TEXT NOT NULL, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (attempt, revision))""")
            db.execute("""CREATE TABLE IF NOT EXISTS aws_check (
                id INTEGER PRIMARY KEY, attempt INTEGER NOT NULL, revision INTEGER NOT NULL,
                phase TEXT NOT NULL, stack TEXT NOT NULL, region TEXT NOT NULL,
                details TEXT NOT NULL DEFAULT '{}', updated TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
            db.execute("BEGIN IMMEDIATE")
            db.execute("CREATE TABLE IF NOT EXISTS shift (attempt INTEGER PRIMARY KEY, seed INTEGER NOT NULL)")
            if not db.execute("SELECT 1 FROM attempt LIMIT 1").fetchone():
                self._new_attempt(db)

    def _new_attempt(self, db):
        seed = self.seed if self.seed is not None else secrets.randbelow(2**31 - 1) + 1
        draft = iam.initial(self.case_for(seed))
        row = db.execute("INSERT INTO attempt(revision,draft) VALUES(0,?)", (json.dumps(draft),))
        db.execute("INSERT INTO shift VALUES(?,?)", (row.lastrowid, seed))

    @property
    def case(self):
        with closing(sqlite3.connect(self.db)) as db:
            return self.case_for(db.execute(
                "SELECT coalesce(seed,0) FROM attempt LEFT JOIN shift ON attempt.id=shift.attempt "
                "ORDER BY attempt.id DESC LIMIT 1").fetchone()[0])

    def state(self):
        with closing(sqlite3.connect(self.db)) as db:
            db.execute("BEGIN")
            state = self._read(db)
        if state["report"] is not None and "console" not in state and not state["live"]:
            expected = iam.grade(self.case_for(state["seed"]), state["draft"])
            return verify_report(state, expected, newest_first=True)
        return state

    def _read(self, db):
        attempt, revision, raw, submitted = db.execute(
            "SELECT id,revision,draft,submitted FROM attempt ORDER BY id DESC LIMIT 1").fetchone()
        draft = json.loads(raw)
        draft.setdefault("citations", [])  # Existing investigations retain their original selections.
        history = db.execute("SELECT revision,report,created FROM validation WHERE attempt=? ORDER BY revision DESC",
                             (attempt,)).fetchall()
        seed = db.execute("SELECT seed FROM shift WHERE attempt=?", (attempt,)).fetchone()
        previous = (1 if submitted else 0)
        last = json.loads(history[previous][1]) if len(history) > previous else None
        return {"attempt": attempt, "revision": revision, "draft": draft, "seed": seed[0] if seed else 0,
                "previous": {"score": last["score"], "checks": last["checks"]} if last else None,
                "live": self.live(db, attempt, revision),
                "report": json.loads(history[0][1]) if submitted and history else None,
                "history": [{"revision": r, "score": json.loads(report)["score"], "time": when}
                            for r, report, when in history]}

    @staticmethod
    def live(db, attempt, revision):
        row = db.execute("""SELECT phase,stack,region,details,updated FROM aws_check
                          WHERE attempt=? AND revision=? ORDER BY id DESC LIMIT 1""",
                         (attempt, revision)).fetchone()
        if row:
            return dict(phase=row[0], stack=row[1], region=row[2], updated=row[4], **json.loads(row[3]))

    @staticmethod
    def ensure_idle(db):
        if db.execute("SELECT 1 FROM aws_check WHERE phase NOT IN ('complete','error') LIMIT 1").fetchone():
            raise Conflict("An AWS check is active or needs cleanup. Reload and check the debrief.")

    def acknowledge_cleanup(self, stack):
        """Release an interrupted local reservation after manual inspection. No AWS calls."""
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("""SELECT id FROM aws_check WHERE stack=?
                              AND phase NOT IN ('complete','error')""", (stack,)).fetchone()
            if not row:
                raise ValueError("No interrupted check matches that stack in this workspace.")
            note = {"message": "Manual cleanup acknowledged. No verified AWS result is available."}
            db.execute("""UPDATE aws_check SET phase='error', details=?, updated=CURRENT_TIMESTAMP
                          WHERE id=?""", (json.dumps(note), row[0]))

    def reserve(self, attempt, revision, stack):
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            self.ensure_idle(db)
            current = self._read(db)
            if (attempt, revision) != (current["attempt"], current["revision"]) or not current["report"]:
                raise Conflict("Validate the latest draft before deploying.")
            if current["live"] and current["live"]["phase"] == "complete":
                raise Conflict("This revision already has AWS results. Reload the debrief.")
            if iam.grade(self.case, current["draft"]) != current["report"]:
                raise Conflict("The exercise has changed. Validate your draft again.")
            cursor = db.execute("""INSERT INTO aws_check(attempt,revision,phase,stack,region)
                                 VALUES(?,?,'checking',?,?)""", (attempt, revision, stack.name, stack.region))
            return cursor.lastrowid, current

    def record(self, run, phase, **details):
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("UPDATE aws_check SET phase=?, details=?, updated=CURRENT_TIMESTAMP WHERE id=?",
                       (phase, json.dumps(details), run))

    def before_update(self, db, action, draft):
        """Mode-specific checks under the same write lock as the draft."""

    def update(self, action, payload):
        if action not in ("save", "validate", "restart") or not isinstance(payload, dict):
            raise ValueError("Unknown operation.")
        attempt, revision = payload.get("attempt"), payload.get("revision")
        if type(attempt) is not int or type(revision) is not int:
            raise ValueError("Supply the current attempt and revision.")
        draft = payload.get("draft")
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            self.ensure_idle(db)
            latest = db.execute("SELECT id, revision FROM attempt ORDER BY id DESC LIMIT 1").fetchone()
            if (attempt, revision) != latest:
                raise Conflict("Another tab changed this attempt. Reload to continue with the saved version.")
            case = self.case_for(self._read(db)["seed"])
            if action != "restart":
                iam.check_draft(case, draft)
            report = iam.grade(case, draft) if action == "validate" else None
            self.before_update(db, action, draft)
            if action == "restart":
                self._new_attempt(db)
            else:
                raw = json.dumps(draft)
                db.execute("UPDATE attempt SET revision=?, draft=?, submitted=? WHERE id=?",
                           (revision + 1, raw, int(report is not None), attempt))
                if report:
                    db.execute("INSERT INTO validation(attempt,revision,draft,report) VALUES(?,?,?,?)",
                               (attempt, revision + 1, raw, json.dumps(report)))
            return self._read(db)
