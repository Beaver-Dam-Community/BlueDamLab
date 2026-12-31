"""Workspace-local drafts with optimistic concurrency and immutable validation history."""

import json
import re
import secrets
import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime
from functools import lru_cache

from iam_duties import DUTIES, ROLES
from lab_json import canonical, decode_json
from . import iam


READ_ERRORS = (sqlite3.Error, OSError, ValueError, KeyError, TypeError, IndexError, AttributeError)


def read_database(path):
    """Open an existing attempt without creating a database or running migrations."""
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)


class Conflict(Exception):
    pass


class UnreadableAttempt(ValueError):
    """A saved attempt cannot safely be displayed or replaced."""


def attempt_row(db, query, *, number=None):
    """Read the newest attempt unless history names a specific earlier row."""
    if number is None:
        row = db.execute(query + " ORDER BY id DESC LIMIT 1").fetchone()
    else:
        row = db.execute(query + " WHERE id=?", (number,)).fetchone()
    if row is None:
        raise UnreadableAttempt("Could not find this attempt. Refresh the list of saved checks.")
    return row


def valid_position(attempt, revision):
    # Both counters must survive a round trip through a browser number.
    return (type(attempt) is int and 0 < attempt < 2**53
            and type(revision) is int and 0 <= revision < 2**53)


@contextmanager
def saved_record(raw, *, row_id=None):
    """Read an existing row under the same validation rules as a submission."""
    try:
        record = decode_json(raw, "saved attempt")
        if not isinstance(record, dict):
            raise ValueError("Expected a saved object.")
        if row_id is not None:
            if not valid_position(record["attempt"], record["revision"]) or record["attempt"] != row_id:
                raise ValueError("Invalid attempt number or revision.")
        yield record
    except (ValueError, TypeError, KeyError, IndexError, AttributeError) as exc:
        raise UnreadableAttempt("Could not read the saved attempt. Keep the original workspace.") from exc


def valid_score(score):
    return type(score) is int and 0 <= score <= 100


# SQLite CURRENT_TIMESTAMP uses a space and no suffix. The other local
# graders write ISO 8601 in UTC. All three screens label the clock as UTC.
# Keep the original calendar day even on runtimes that normalize 24:00 to tomorrow.
_CHECK_TIME = re.compile(
    r"\d{4}-\d\d-\d\d[ T](?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d(?:\.\d{1,6})?(?:Z|\+00:00)?", re.ASCII
)


def valid_check_time(value):
    if not isinstance(value, str) or not _CHECK_TIME.fullmatch(value):
        return False
    try:
        datetime.fromisoformat(value.removesuffix("Z"))
    except ValueError:
        return False
    return True


def same_submission(raw, recorded):
    """A replay can earn the same score with different evidence selections."""
    if not isinstance(raw, str) or not isinstance(recorded, str):
        return False
    if raw == recorded:
        return True
    try:
        current = decode_json(raw, "saved answers")
        submitted = decode_json(recorded, "submitted answers")
        if not isinstance(current, dict) or not isinstance(submitted, dict):
            return False
        # Empty citations were implicit before the evidence notebook.
        current.setdefault("citations", [])
        submitted.setdefault("citations", [])
        return canonical(current) == canonical(submitted)
    except (TypeError, ValueError):
        return False


def iam_snapshot(raw):
    """A broken validation must not prevent access to the separate draft."""
    try:
        report = decode_json(raw, "IAM validation")
    except (ValueError, TypeError):
        return None
    if not isinstance(report, dict) or not valid_score(report.get("score")):
        return None
    checks = report.get("checks")
    # Historical reports feed the access comparison even when the current
    # grade is sound. Require a complete matrix and usable grant lists.
    if not isinstance(checks, list) or len(checks) != len(DUTIES) * len(ROLES):
        return None
    seen = set()
    for check in checks:
        if not isinstance(check, dict):
            return None
        role, duty = check.get("role"), check.get("duty")
        after = check.get("after")
        if (role not in ROLES or not isinstance(duty, str) or duty not in DUTIES
                or (role, duty) in seen or not isinstance(check.get("passed"), bool)
                or check.get("observed") not in ("allow", "deny")
                or not isinstance(after, list)
                or not all(isinstance(name, str) and name for name in after)):
            return None
        seen.add((role, duty))
    return report


def restore_grade_fields(state):
    """Supply missing local grade metadata in memory without inventing a score."""
    history = state.get("history")
    if not isinstance(history, list):
        # Preserve malformed data on the next write. A marker has no score or
        # timestamp, so local_history never exposes its contents to the UI.
        state["history"] = []
        batch = state.get("batch")
        # The first replayed audit batch can be greater than one. Only
        # checks actually made in this workspace belong to its history.
        if type(batch) is int and type(state.get("batchOffset")) is int:
            batch -= state["batchOffset"]
        numbered = type(batch) is int and 0 < batch <= state["revision"] and batch < 2**31 - 1
        if history is not None or numbered:
            marker = {"unreadableHistory": history}
            if numbered:
                marker["priorBatches"] = batch
            state["history"].append(marker)
    state.setdefault("report", None)
    return state


def history_offset(state):
    """Extra checks represented by a single unreadable history marker, if known."""
    history = state["history"]
    first = history[0] if history else None
    if not isinstance(first, dict) or "unreadableHistory" not in first:
        return 0
    count = first.get("priorBatches")
    if type(count) is int and 0 < count <= state["revision"] - len(history) + 1:
        return count - 1
    return None


def local_history(state, *, maxima):
    """Keep incomplete snapshots on disk, out of the debrief and its comparisons."""
    def usable(row):
        if (not isinstance(row, dict) or not valid_score(row.get("score"))
                or not valid_check_time(row.get("checked"))):
            return False
        if "revision" in row and (type(row["revision"]) is not int or not 0 < row["revision"] <= state["revision"]):
            return False
        points = row.get("points")
        if isinstance(maxima, dict):
            if "points" not in row:  # Older S3 histories stored totals only.
                return True
            if not isinstance(points, dict) or points.keys() != maxima.keys():
                return False
            values = [points[name] for name in maxima]
            limits = maxima.values()
        else:
            if not isinstance(points, list) or len(points) != len(maxima):
                return False
            values, limits = points, maxima
        # Every check in these two rubrics is all-or-nothing. A plausible
        # total alone cannot establish a usable previous breakdown.
        return (all(type(value) is int and value in (0, limit) for value, limit in zip(values, limits))
                and sum(values) == row["score"])

    history = state["history"]
    if state["report"] is not None and (not history or not usable(history[-1])):
        return dict(state, report=None, history=[], needsReview=True)
    visible = [(i, row) for i, row in enumerate(history, 1) if usable(row)]
    if len(visible) == len(history):
        return state
    if not visible:
        # Losing the only grade must not turn an interrupted check into a
        # first visit. The dashboard and CLI both read this in-memory flag.
        return dict(state, history=[], partialHistory=True, needsReview=True)

    # A gap in the list must not turn check 3 into check 2. The first entry
    # can represent an entire lost history. Only a saved batch counter tells
    # us how many checks that entry stands for.
    offset = history_offset(state)
    numbered = [dict(row, number=i + offset if offset is not None else None) for i, row in visible]
    return dict(state, history=numbered, partialHistory=True)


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
    def __init__(self, root, *, seed=0, demo=False, initialize=True):
        self.db = root / "iam-001.incident.sqlite3"
        self.seed = None if demo else seed
        self.case_for = lru_cache(maxsize=4)(iam.case_file)
        # Cache immutable replay results by shift and exact submitted draft.
        # Never cache the comparison outcome by revision alone.
        self.replay_grade = lru_cache(maxsize=256)(self._replay_grade)
        self._history_grader = None
        if not initialize:
            return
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
                # Present the authored first shift on each fresh demo launch.
                self._new_attempt(db, 0 if demo else self.seed)

    def _new_attempt(self, db, seed):
        if seed is None:
            seed = secrets.randbelow(2**31 - 1) + 1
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
        with closing(read_database(self.db)) as db:
            db.execute("BEGIN")
            state = self._read(db)
        if state["report"] is not None and "console" not in state and not state["live"]:
            expected = iam.grade(self.case_for(state["seed"]), state["draft"])
            return verify_report(state, expected, newest_first=True)
        return state

    @staticmethod
    def _seed(db, attempt):
        row = db.execute("SELECT seed FROM shift WHERE attempt=?", (attempt,)).fetchone()
        return row[0] if row else 0

    def _replay_grade(self, seed, raw):
        draft = decode_json(raw, "IAM validation draft")
        if not isinstance(draft, dict):
            raise ValueError("Expected a saved IAM draft.")
        draft.setdefault("citations", [])
        if self._history_grader is None:
            self._history_grader = iam.load_grader(iam.FOLDER)
        return canonical(iam.grade(self.case_for(seed), draft, grader=self._history_grader))

    def _matches_history(self, seed, raw, report):
        try:
            return self.replay_grade(seed, raw) == canonical(report)
        except (ValueError, TypeError):
            return False

    @staticmethod
    def _attempt(db, *, number=None):
        row = attempt_row(db, "SELECT id,revision,draft,submitted FROM attempt", number=number)
        if (not valid_position(row[0], row[1])
                or type(row[3]) is not int or row[3] not in (0, 1)):
            raise UnreadableAttempt("Could not read the saved attempt. Keep the original workspace.")
        return row

    @staticmethod
    def _draft(case, raw):
        with saved_record(raw) as draft:
            draft.setdefault("citations", [])  # Preserve earlier investigations.
            iam.check_draft(case, draft)
            return draft

    def _read(self, db):
        attempt, revision, raw, submitted = self._attempt(db)
        seed = self._seed(db, attempt)
        draft = self._draft(self.case_for(seed), raw)
        history = []
        current = previous = None
        for rev, recorded, raw_report, created in db.execute(
                "SELECT revision,draft,report,created FROM validation WHERE attempt=? ORDER BY revision DESC", (attempt,)):
            if type(rev) is not int or not 0 < rev <= revision or not valid_check_time(created):
                continue
            if rev == revision and (not submitted or not same_submission(raw, recorded)):
                continue
            report = iam_snapshot(raw_report)
            if report is None or (rev < revision and not self._matches_history(seed, recorded, report)):
                continue
            history.append(dict(revision=rev, score=report["score"], time=created))
            if rev == revision and submitted:
                current = report
            elif rev < revision and previous is None:
                previous = {"score": report["score"], "checks": report["checks"]}
        incomplete = submitted and current is None
        return {"attempt": attempt, "revision": revision, "draft": draft, "seed": seed,
                "previous": None if incomplete else previous,
                "live": self.live(db, attempt, revision),
                "report": current, "history": [] if incomplete else history,
                **({"needsReview": True} if incomplete else {})}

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

    def update(self, action, payload, *, same_shift=False):
        if action not in ("save", "validate", "restart") or not isinstance(payload, dict):
            raise ValueError("Unknown operation.")
        attempt, revision = payload.get("attempt"), payload.get("revision")
        if type(attempt) is not int or type(revision) is not int:
            raise ValueError("Supply the current attempt and revision.")
        draft = payload.get("draft")
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            self.ensure_idle(db)
            latest = self._attempt(db)
            if (attempt, revision) != latest[:2]:
                raise Conflict("Another tab changed this attempt. Reload to continue with the saved version.")
            case = self.case_for(self._seed(db, attempt))
            # Another tab may still hold the original revision after a failed read.
            self._draft(case, latest[2])
            if action != "restart":
                iam.check_draft(case, draft)
            report = iam.grade(case, draft) if action == "validate" else None
            self.before_update(db, action, draft)
            if action == "restart":
                self._new_attempt(db, case["seed"] if same_shift else self.seed)
            else:
                raw = json.dumps(draft)
                db.execute("UPDATE attempt SET revision=?, draft=?, submitted=? WHERE id=?",
                           (revision + 1, raw, int(report is not None), attempt))
                if report:
                    db.execute("INSERT INTO validation(attempt,revision,draft,report) VALUES(?,?,?,?)",
                               (attempt, revision + 1, raw, json.dumps(report)))
            return self._read(db)
