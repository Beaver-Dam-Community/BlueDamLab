"""Transactional local history for exercises with rotating verification batches."""

import json
import secrets
import sqlite3
from contextlib import closing
from datetime import datetime, timezone

from .history import PriorChecks, current_submission_matches, record_grade, restore_positions
from .store import (Conflict, attempt_row, history_offset, local_history, read_database,
                    restore_grade_fields, saved_record, valid_position, verify_report)


def committed_batches(state):
    """A recovered history may start with one opaque entry for several grades."""
    # Reopening check N keeps its verification events without inventing
    # entries for the N-1 checks that were never part of this demo.
    return state.get("batchOffset", 0) + len(state["history"]) + (history_offset(state) or 0)


class BatchStore:
    """A numbered shift has a stable baseline and fresh receipts on each grade.

    Subclasses supply scenario and schema identifiers, point maxima, a case
    factory, draft validation, evaluation and a learner-facing view. Each uses
    its own SQLite file and writes the grade and attempt in one transaction.
    """

    def __init__(self, root, *, demo=False, first_batch=None, initialize=True):
        if first_batch is not None and not demo:
            raise ValueError("Reopen a saved report in an offline demo.")
        self.db = root / f"{self.scenario}.local.sqlite3"
        self.prior = PriorChecks(self.scenario)
        if not initialize:
            return
        root.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS shifts (id INTEGER PRIMARY KEY, data TEXT NOT NULL)")
            db.execute("BEGIN IMMEDIATE")
            if not db.execute("SELECT 1 FROM shifts LIMIT 1").fetchone():
                if first_batch is not None:
                    seed, batch = first_batch
                    self._start(db, 1, seed, batch=batch)
                else:
                    self._start(db, 1, 0 if demo else secrets.randbelow(2**31))

    @classmethod
    def _start(cls, db, attempt, seed, *, batch=1):
        if type(batch) is not int or not 1 <= batch < 2**31:
            raise ValueError("Choose a valid starting verification batch.")
        if not valid_position(attempt, 0):
            raise ValueError("No more attempts fit in this workspace.")
        state = dict(attempt=attempt, revision=0, seed=seed, history=[], report=None,
                     draft=cls.make_draft(cls.make_case(seed)))
        if batch > 1:
            state["batchOffset"] = batch - 1
        db.execute("INSERT INTO shifts VALUES (?, ?)", (attempt, json.dumps(state)))
        return state

    @classmethod
    def _read(cls, db, *, number=None):
        row, raw = attempt_row(db, "SELECT id, data FROM shifts", number=number)
        with saved_record(raw, row_id=row) as state:
            cls.validate(cls.make_case(state["seed"]), state["draft"])
            offset = state.get("batchOffset", 0)
            if type(offset) is not int or not 0 <= offset < 2**31 - 1:
                raise ValueError("Invalid initial verification batch.")
            restore_positions(db, restore_grade_fields(state))
            batch = state.get("batch")
            if (type(batch) is int and committed_batches(state) < batch < 2**31
                    and batch - offset <= state["revision"]):
                # Older workspaces may not have an archive to locate the gap.
                # Keep the original list intact, count only local batches, and
                # resume after the last known batch without renumbering rows.
                state["history"] = [{"unreadableHistory": state["history"], "priorBatches": batch - offset}]
            return state

    def state(self):
        with closing(read_database(self.db)) as db:
            db.execute("BEGIN")
            return self._checked_submission(db, self._read(db))

    def _checked_submission(self, db, state):
        if not current_submission_matches(db, self.scenario, state):
            return dict(state, report=None, history=[], needsReview=True)
        return self._checked(self.prior.verified(db, state))

    @classmethod
    def _checked(cls, state):
        # Count committed grades before incomplete history rows are hidden.
        batch = committed_batches(state) if "batch" in state else 0
        state = local_history(state, maxima=cls.maxima)
        if state["report"] is not None:
            if type(state.get("batch", 0)) is not int or state.get("batch", 0) != batch:
                return dict(state, report=None, needsReview=True, history=[])
            expected = cls.evaluate(state["seed"], state["draft"], batch)
            expected["checked"] = state["history"][-1]["checked"]
            return verify_report(state, expected)
        return state

    def action(self, payload, *, same_shift=False):
        if not isinstance(payload, dict) or payload.keys() != {"action", "attempt", "revision", "draft"}:
            raise ValueError(f"Provide a {self.scenario.upper()} action, attempt, revision and draft.")
        action = payload["action"]
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            state = self._read(db)
            if any(type(payload[k]) is not int or payload[k] != state[k] for k in ("attempt", "revision")):
                raise Conflict("Another tab changed this attempt. Download your draft or reload the latest version.")
            if action == "restart" and payload["draft"] is None:
                seed = state["seed"]
                if not same_shift:
                    seed = secrets.randbelow(2**31 - 3) // 3 * 3 + (seed + 1) % 3
                return self.view(self._start(db, state["attempt"] + 1, seed))
            if action not in ("save", "grade"):
                raise ValueError("Choose save, grade or a confirmed restart.")
            draft = payload["draft"]
            self.validate(self.make_case(state["seed"]), draft)
            if action == "save" and draft == state["draft"]:
                return self.view(self._checked_submission(db, state))
            if not valid_position(state["attempt"], state["revision"] + 1):
                raise ValueError("No more revisions fit in this attempt. Download the report and restart.")
            state.update(draft=draft, revision=state["revision"] + 1, report=None)
            if action == "grade":
                state["batch"] = committed_batches(state) + 1
                report = self.evaluate(state["seed"], draft, state["batch"])
                checked = datetime.now(timezone.utc).isoformat(timespec="seconds")
                state["history"].append(dict(score=report["score"], checked=checked, revision=state["revision"],
                                             points=[c["points"] for c in report["checks"]]))
                state["report"] = dict(report, checked=checked)
                record_grade(db, dict(scenario=self.scenario, schema=self.schema, mode="local",
                                      **{k: state[k] for k in ("attempt", "revision", "seed", "batch", "draft", "report")}))
            db.execute("UPDATE shifts SET data=? WHERE id=?", (json.dumps(state), state["attempt"]))
            checked_state = self.prior.verified(db, state)
            return self.view(local_history(checked_state, maxima=self.maxima))
