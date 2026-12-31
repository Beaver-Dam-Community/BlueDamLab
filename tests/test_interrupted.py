"""Offline replay, stale grade handling and workspace isolation."""

import json
import sqlite3
import tempfile
import threading
import unittest
from contextlib import closing
from http.client import HTTPConnection
from io import BytesIO
from pathlib import Path
from unittest.mock import Mock

from incident.recovery import Recovery, review
from incident.server import dashboard, make_server
from incident.store import Workspace
from incident.trail import Trail


class InterruptedPractice(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.iam = Workspace(self.root)
        self.s3 = Recovery(self.root, demo=True)
        self.trail = Trail(self.root, demo=True)

    def action(self, action, value=""):
        view = self.s3.view()
        return self.s3.action(dict(action=action, value=value, attempt=view["attempt"], revision=view["revision"]))

    def test_replay_uses_training_versions_and_choices_instead_of_exported_grade(self):
        self.action("cite", "EV-004")
        self.action("choose", "r01")
        self.action("copy", "local-r01")
        self.action("copy", "local-copy-1")
        self.action("remove", "local-copy-1")
        for expected in (100, 80):
            if expected == 80:
                self.action("remove", "local-r03")
            view = self.action("grade")
            record = json.loads(json.dumps(dict(view, scenario="s3-003", schema="bluedamlab.s3.v1")))
            record.update(report={"score": 1}, history=[], objects=[])
            actual = review(record)
            self.assertEqual(actual["score"], expected)
            self.assertEqual(actual["checks"], view["report"]["checks"])
        for change in (dict(mode="aws"), dict(schema=None), dict(receipt={}), dict(versions=[])):
            with self.assertRaises(ValueError):
                review(dict(record, **change))
        for change in (dict(seed=True), dict(seed=-1), dict(copies=[False]), dict(copies=[3]),
                       dict(copies=[1] * 41), dict(removed=["local-status"]), dict(removed=["local-copy-12"]),
                       dict(removed=["local-r02"] * 2), dict(event="other"), dict(choice="r05")):
            with self.assertRaises(ValueError):
                review(dict(record, replay=dict(record["replay"], **change)))

    def test_read_recalculates_current_grades_and_keeps_answers_and_disk_history(self):
        iam = self.iam.update("validate", self.iam.state())
        s3 = self.action("grade")
        trail = self.trail.action(dict(action="grade", attempt=1, revision=0, draft=self.trail.state()["draft"]))
        self.assertEqual(self.iam.state(), iam)
        self.assertEqual(self.trail.state()["report"], trail["report"])
        self.assertEqual(self.s3.view()["report"], s3["report"])
        with closing(sqlite3.connect(self.iam.db)) as db, db:
            report = dict(iam["report"], passed=True, score=100)
            db.execute("UPDATE validation SET report=?", (json.dumps(report),))
        for store, table in ((self.s3, "runs"), (self.trail, "shifts")):
            with closing(sqlite3.connect(store.db)) as db, db:
                state = store._read(db)
                state["report"]["checks"][0]["detail"] = "outdated rubric"
                db.execute(f"UPDATE {table} SET data=?", (json.dumps(state),))
        views = self.iam.state(), self.s3.view(), self.trail.state()
        self.assertEqual(views[0]["draft"], iam["draft"])
        self.assertEqual(views[1]["objects"], s3["objects"])
        self.assertEqual(views[2]["draft"], trail["draft"])
        for state in views:
            self.assertIsNone(state["report"])
            self.assertTrue(state["needsReview"])
        for item in dashboard(views[0], views[1], trail=views[2]).values():
            self.assertTrue(item["recheck"])
            self.assertIsNone(item["score"])
        with closing(sqlite3.connect(self.iam.db)) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM validation").fetchone()[0], 1)
        # IAM saves each submitted draft, so the disputed grade can also be
        # excluded from historical comparisons after a successful recheck.
        fresh = self.iam.update("validate", views[0])
        self.assertIsNotNone(fresh["report"])
        self.assertIsNone(fresh["previous"])
        self.assertEqual([h["revision"] for h in fresh["history"]], [2])
        with closing(sqlite3.connect(self.iam.db)) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM validation").fetchone()[0], 2)
        for state in (self.action("grade"),
                      self.trail.action(dict(action="grade", attempt=1, revision=1, draft=trail["draft"]))):
            self.assertIsNotNone(state["report"])
            self.assertEqual(len(state["history"]), 2)

    def test_breakdown_must_match_even_when_saved_total_is_unchanged(self):
        self.action("grade")
        self.trail.action(dict(action="grade", attempt=1, revision=0, draft=self.trail.state()["draft"]))
        for store, table in ((self.s3, "runs"), (self.trail, "shifts")):
            with closing(sqlite3.connect(store.db)) as db, db:
                state = store._read(db)
                points = state["history"][-1]["points"]
                points["Incident evidence" if table == "runs" else 0] = -1
                db.execute(f"UPDATE {table} SET data=?", (json.dumps(state),))
        for state in (self.s3.view(), self.trail.state()):
            self.assertTrue(state["needsReview"])
            self.assertIsNone(state["report"])

    def test_invalid_earlier_breakdowns_are_skipped_even_when_the_sum_still_matches(self):
        for revision in range(3):
            self.action("grade")
            self.trail.action(dict(action="grade", attempt=1, revision=revision, draft=self.trail.state()["draft"]))
        for store, table, read in ((self.s3, "runs", self.s3.view), (self.trail, "shifts", self.trail.state)):
            original = read()
            with closing(sqlite3.connect(store.db)) as db, db:
                state = store._read(db)
                row = state["history"][1]
                if table == "runs":
                    row["points"]["Unknown check"] = row["points"].pop("Incident evidence")
                else:
                    # Move one point between two categories without changing the sum.
                    points = row["points"]
                    points[points.index(0)] = 1
                    points[next(i for i, p in enumerate(points) if p > 1)] -= 1
                db.execute(f"UPDATE {table} SET data=?", (json.dumps(state),))
            before = store.db.read_bytes()
            view = read()
            self.assertEqual(view["report"], original["report"])
            self.assertEqual([h["score"] for h in view["history"]], [original["history"][i]["score"] for i in (0, 2)])
            self.assertTrue(view["partialHistory"])
            self.assertEqual([h["number"] for h in view["history"]], [1, 3])
            self.assertEqual(before, store.db.read_bytes())

    def test_incomplete_history_does_not_block_the_dashboard_or_another_grade(self):
        iam = self.iam.update("validate", self.iam.state())
        s3 = self.action("grade")
        trail = self.trail.action(dict(action="grade", attempt=1, revision=0, draft=self.trail.state()["draft"]))
        with closing(sqlite3.connect(self.iam.db)) as db, db:
            db.execute("UPDATE validation SET report='{}'")
        for store, table in ((self.s3, "runs"), (self.trail, "shifts")):
            with closing(sqlite3.connect(store.db)) as db, db:
                state = store._read(db)
                del state["history"][-1]["checked" if table == "runs" else "points"]
                db.execute(f"UPDATE {table} SET data=?", (json.dumps(state),))
        for name, read in (("iam", self.iam.state), ("s3", self.s3.view), ("trail", self.trail.state)):
            with self.subTest(name=name):
                state = read()
                self.assertTrue(state["needsReview"])
                self.assertIsNone(state["report"])
        views = self.iam.state(), self.s3.view(), self.trail.state()
        self.assertTrue(all(v["recheck"] for v in dashboard(*views[:2], trail=views[2]).values()))
        self.assertEqual(views[0]["draft"], iam["draft"])
        self.assertEqual(views[1]["objects"], s3["objects"])
        self.assertEqual(views[2]["draft"], trail["draft"])
        saved = self.trail.action(dict(action="save", attempt=1, revision=1, draft=trail["draft"]))
        self.assertIsNone(saved["report"])
        for fresh, read in ((self.iam.update("validate", views[0]), self.iam.state),
                            (self.action("grade"), self.s3.view),
                            (self.trail.action(dict(action="grade", attempt=1, revision=1, draft=trail["draft"])),
                             self.trail.state)):
            self.assertIsNotNone(fresh["report"])
            self.assertEqual(len(fresh["history"]), 1)
            self.assertEqual(read()["history"], fresh["history"])
            self.assertEqual(read()["report"], fresh["report"])
        with closing(sqlite3.connect(self.iam.db)) as db:
            self.assertEqual(db.execute("SELECT report FROM validation WHERE revision=1").fetchone()[0], "{}")
        for store in (self.s3, self.trail):
            with closing(sqlite3.connect(store.db)) as db:
                self.assertEqual(len(store._read(db)["history"]), 2)

    def test_missing_summaries_keep_exact_check_numbers_and_the_next_audit_batch(self):
        self.trail = Trail(self.root / "resumed", demo=True, first_batch=(0, 6))
        for i in range(4):
            if i == 1:
                self.action("choose", "r01")
            self.action("grade")
            latest = self.trail.action(dict(action="grade", attempt=1, revision=i, draft=self.trail.state()["draft"]))
        self.assertEqual(latest["batch"], 9)
        for store, table, read in ((self.s3, "runs", self.s3.view), (self.trail, "shifts", self.trail.state)):
            with self.subTest(table=table):
                with closing(sqlite3.connect(store.db)) as db, db:
                    original = store._read(db)
                    rows = original["history"]
                    retained = [rows[0], rows[2], rows[3]]
                    db.execute(f"UPDATE {table} SET data=?", (json.dumps(dict(original, history=retained)),))
                before = store.db.read_bytes()
                viewed = read()
                self.assertEqual(viewed["report"], original["report"])
                self.assertTrue(viewed["partialHistory"])
                self.assertEqual([h["number"] for h in viewed["history"]], [1, 3, 4])
                self.assertEqual(before, store.db.read_bytes())
                if table == "shifts":
                    fresh = store.action(dict(action="grade", attempt=1, revision=4, draft=latest["draft"]))
                    self.assertEqual(fresh["batch"], 10)
                    self.assertNotEqual(fresh["report"]["results"], latest["report"]["results"])
                else:
                    fresh = self.action("grade")
                self.assertEqual([h["number"] for h in fresh["history"]], [1, 3, 4, 5])
                self.assertEqual(read()["history"], fresh["history"])
                with closing(sqlite3.connect(store.db)) as db:
                    raw = json.loads(db.execute(f"SELECT data FROM {table}").fetchone()[0])
                    self.assertEqual([raw["history"][i] for i in (0, 2, 3)], retained)
                    self.assertNotIn("score", raw["history"][1])
                    self.assertEqual(db.execute("SELECT count(*) FROM local_reports").fetchone()[0], 5)

    def test_missing_last_summary_never_promotes_the_previous_grade(self):
        for i in range(3):
            self.action("grade")
            audit = self.trail.action(dict(action="grade", attempt=1, revision=i, draft=self.trail.state()["draft"]))
        for store, table, read in ((self.s3, "runs", self.s3.view), (self.trail, "shifts", self.trail.state)):
            with self.subTest(table=table):
                with closing(sqlite3.connect(store.db)) as db, db:
                    data = store._read(db)
                    data["history"].pop()
                    db.execute(f"UPDATE {table} SET data=?", (json.dumps(data),))
                snapshot = store.db.read_bytes()
                state = read()
                self.assertIsNone(state["report"])
                self.assertTrue(state["needsReview"])
                self.assertEqual(store.db.read_bytes(), snapshot)
                if table == "shifts":
                    fresh = store.action(dict(action="grade", attempt=1, revision=3, draft=audit["draft"]))
                    self.assertEqual(fresh["batch"], 4)
                else:
                    fresh = self.action("grade")
                self.assertEqual([h["number"] for h in fresh["history"]], [1, 2, 4])

    def test_unlinked_audit_gap_uses_the_stored_counter_without_inventing_rows(self):
        for i in range(4):
            latest = self.trail.action(dict(action="grade", attempt=1, revision=i, draft=self.trail.state()["draft"]))
        with closing(sqlite3.connect(self.trail.db)) as db, db:
            state = self.trail._read(db)
            state["history"].pop(1)
            for row in state["history"]:
                del row["revision"]
            db.execute("DROP TABLE local_reports")
            db.execute("UPDATE shifts SET data=?", (json.dumps(state),))
        before = self.trail.db.read_bytes()
        self.assertTrue(self.trail.state()["needsReview"])
        self.assertEqual(self.trail.db.read_bytes(), before)
        fresh = self.trail.action(dict(action="grade", attempt=1, revision=4, draft=latest["draft"]))
        self.assertEqual(fresh["batch"], 5)
        self.assertEqual([h["number"] for h in fresh["history"]], [5])
        self.assertEqual(self.trail.state()["report"], fresh["report"])
        with closing(sqlite3.connect(self.trail.db)) as db:
            self.assertEqual(self.trail._read(db)["history"][0]["unreadableHistory"], state["history"])

    def test_invalid_audit_offset_does_not_silently_start_a_different_batch(self):
        current = self.trail.action(dict(action="grade", attempt=1, revision=0, draft=self.trail.state()["draft"]))
        with closing(sqlite3.connect(self.trail.db)) as db:
            original = self.trail._read(db)
            for offset in ("bad", False, -1, 2**31 - 1, None):
                with self.subTest(offset=offset):
                    with db:
                        db.execute("UPDATE shifts SET data=?", (json.dumps(dict(original, batchOffset=offset)),))
                    before = self.trail.db.read_bytes()
                    with self.assertRaisesRegex(ValueError, "Keep the original workspace"):
                        self.trail.state()
                    with self.assertRaisesRegex(ValueError, "Keep the original workspace"):
                        self.trail.action(dict(action="grade", attempt=1, revision=1, draft=current["draft"]))
                    self.assertEqual(before, self.trail.db.read_bytes())

    def test_non_list_history_keeps_the_draft_and_allows_a_fresh_grade(self):
        self.action("choose", "r01")
        self.action("grade")
        draft = dict(self.trail.state()["draft"], event="EV-103")
        for revision in range(3):
            self.trail.action(dict(action="grade", attempt=1, revision=revision, draft=draft))
        for store, table, read in ((self.s3, "runs", self.s3.view), (self.trail, "shifts", self.trail.state)):
            snapshot = sqlite3.connect(":memory:")
            self.addCleanup(snapshot.close)
            with closing(sqlite3.connect(store.db)) as db:
                initial = store._read(db)
                db.backup(snapshot)
            for broken in ({"score": 100}, "partial data", 2, False, {}):
                with self.subTest(table=table, broken=broken):
                    raw = json.dumps(dict(initial, history=broken))
                    with closing(sqlite3.connect(store.db)) as db, db:
                        # Reset the complete fixture, including replay records from prior subtests.
                        snapshot.backup(db)
                        db.execute(f"UPDATE {table} SET data=?", (raw,))
                    view = read()
                    self.assertTrue(view["needsReview"])
                    self.assertIsNone(view["report"])
                    self.assertEqual(view["history"], [])
                    with closing(sqlite3.connect(store.db)) as db:
                        self.assertEqual(db.execute(f"SELECT data FROM {table}").fetchone()[0], raw)
                    if table == "runs":
                        self.assertEqual(view["choice"], "r01")
                        fresh = self.action("grade")
                    else:
                        self.assertEqual(view["draft"], draft)
                        fresh = store.action(dict(action="grade", attempt=1, revision=3, draft=draft))
                        self.assertEqual(fresh["batch"], 4)
                    self.assertEqual(len(fresh["history"]), 1)
                    self.assertNotIn("unreadableHistory", json.dumps(fresh))
                    self.assertTrue(fresh["partialHistory"])
                    self.assertEqual(fresh["history"][0]["number"], 4 if table == "shifts" else None)
                    self.assertIsNotNone(fresh["report"])
                    self.assertEqual(read()["report"], fresh["report"])
                    with closing(sqlite3.connect(store.db)) as db:
                        history = store._read(db)["history"]
                        self.assertEqual(history[0]["unreadableHistory"], broken)

    def test_unreadable_latest_validation_never_resurrects_an_older_iam_grade(self):
        first = self.iam.update("validate", self.iam.state())
        second = self.iam.update("validate", first)
        for damaged in ("{", "null", '{"score":100,"checks":[null]}'):
            with closing(sqlite3.connect(self.iam.db)) as db, db:
                db.execute("UPDATE validation SET report=? WHERE revision=2", (damaged,))
            state = self.iam.state()
            self.assertTrue(state["needsReview"])
            self.assertIsNone(state["report"])
            self.assertIsNone(state["previous"])
            self.assertEqual(state["draft"], second["draft"])
        fresh = self.iam.update("validate", state)
        self.assertEqual([h["revision"] for h in fresh["history"]], [3, 1])
        self.assertEqual(fresh, self.iam.state())

    def test_incomplete_iam_decisions_cannot_become_comparison_baselines(self):
        first = self.iam.update("validate", self.iam.state())
        second = self.iam.update("validate", first)
        self.assertEqual(second["previous"]["checks"], first["report"]["checks"])
        for problem in ("missing grants", "invalid grant", "duplicate decision", "unknown result"):
            with self.subTest(problem=problem):
                report = json.loads(json.dumps(first["report"]))
                checks = report["checks"]
                if problem == "missing grants":
                    del checks[0]["after"]
                elif problem == "invalid grant":
                    checks[0]["after"] = [None]
                elif problem == "duplicate decision":
                    checks[1] = checks[0]
                else:
                    checks[0]["observed"] = "unknown"
                raw = json.dumps(report)
                with closing(sqlite3.connect(self.iam.db)) as db, db:
                    db.execute("UPDATE validation SET report=? WHERE revision=1", (raw,))
                result = self.iam.state()
                self.assertIsNone(result["previous"])
                self.assertEqual(result["report"], second["report"])
                self.assertEqual([h["revision"] for h in result["history"]], [2])
                with closing(sqlite3.connect(self.iam.db)) as db:
                    self.assertEqual(db.execute("SELECT report FROM validation WHERE revision=1").fetchone()[0], raw)

    def test_iam_compares_only_reproducible_historical_grades(self):
        first = self.iam.update("validate", self.iam.state())
        second = self.iam.update("validate", first)
        third = self.iam.update("validate", second)
        self.assertEqual(len(third["history"]), 3)
        draft = json.dumps(second["draft"])
        report = second["report"]
        original = json.dumps(report)
        wrong_grant = json.loads(original)
        wrong_grant["checks"][0]["after"] = ["unrecorded-policy"]
        altered_answer = dict(second["draft"], guardrail=self.iam.case["guardrails"][1]["id"])
        for damaged, saved in (
            (draft, json.dumps(wrong_grant)),
            (draft, json.dumps(dict(report, passed=not report["passed"]))),
            (draft, original.replace('"score":', '"score":0,"score":', 1)),
            (json.dumps(altered_answer), original),
            ("null", original),
            ("{", original),
        ):
            with self.subTest(damaged=damaged, saved=saved):
                with closing(sqlite3.connect(self.iam.db)) as db, db:
                    db.execute("UPDATE validation SET draft=?,report=? WHERE revision=2", (damaged, saved))
                state = self.iam.state()
                self.assertEqual(state["report"], third["report"])
                self.assertEqual([h["revision"] for h in state["history"]], [3, 1])
                self.assertEqual(state["previous"]["checks"], first["report"]["checks"])
                with closing(sqlite3.connect(self.iam.db)) as db:
                    self.assertEqual(db.execute("SELECT draft,report FROM validation WHERE revision=2").fetchone(),
                                     (damaged, saved))

    def test_boolean_zero_is_not_a_valid_number_of_points(self):
        self.action("grade")
        self.trail.action(dict(action="grade", attempt=1, revision=0, draft=self.trail.state()["draft"]))
        for store, table in ((self.s3, "runs"), (self.trail, "shifts")):
            with closing(sqlite3.connect(store.db)) as db, db:
                state = store._read(db)
                points = state["history"][-1]["points"]
                key = "Incident evidence" if table == "runs" else 0
                self.assertEqual(points[key], 0)
                points[key] = False
                db.execute(f"UPDATE {table} SET data=?", (json.dumps(state),))
        for state in (self.s3.view(), self.trail.state()):
            self.assertIsNone(state["report"])
            self.assertTrue(state["needsReview"])

    def test_tab_closing_during_a_response_never_retries_a_completed_grade(self):
        with make_server(self.root) as server:
            host = f"127.0.0.1:{server.server_port}"

            def deliver(request, failures):
                connection = Mock()
                connection.makefile.return_value = BytesIO(request)
                connection.sendall.side_effect = failures
                server.RequestHandlerClass(connection, ("127.0.0.1", 10000), server)
                self.assertEqual(connection.sendall.call_count, len(failures))

            get = f"GET /api/recovery HTTP/1.1\r\nHost: {host}\r\n\r\n".encode()
            for error in (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
                with self.subTest(error=error):
                    deliver(get, [error()])
                    deliver(get, [None, error()])
            with self.assertRaisesRegex(OSError, "unrelated"):
                deliver(get, [OSError("unrelated")])

            state = server.store.state()
            body = json.dumps(state).encode()
            post = (f"POST /api/validate HTTP/1.1\r\nHost: {host}\r\nOrigin: http://{host}\r\n"
                    f"Content-Type: application/json\r\nContent-Length: {len(body)}\r\n\r\n").encode() + body
            deliver(post, [None, ConnectionAbortedError()])
            reopened = self.iam.state()
            self.assertEqual(reopened["revision"], state["revision"] + 1)
            self.assertEqual(len(reopened["history"]), 1)
            self.assertEqual(reopened["report"]["score"], reopened["history"][0]["score"])

    def test_reused_port_cannot_send_queued_edits_to_another_workspace(self):
        def scope(root, prior=None):
            with make_server(root) as server:
                worker = threading.Thread(target=server.serve_forever, daemon=True)
                worker.start()
                try:
                    host = f"127.0.0.1:{server.server_port}"
                    with closing(HTTPConnection(host, timeout=5)) as conn:
                        conn.request("GET", "/api/incident")
                        response = conn.getresponse()
                        token = response.getheader("X-Lab-Workspace")
                        state = json.loads(response.read())["state"]
                        if prior:
                            headers = {"X-Lab-Workspace": prior, "Origin": "http://" + host,
                                       "Content-Type": "application/json"}
                            conn.request("POST", "/api/validate", json.dumps(state), headers)
                            self.assertEqual(conn.getresponse().status, 409)
                            self.assertEqual(server.store.state()["revision"], 0)
                        return token
                finally:
                    server.shutdown()
                    worker.join()

        first = scope(self.root)
        self.assertTrue(first)
        self.assertEqual(first, scope(self.root))
        self.assertNotEqual(first, scope(self.root / "other", first))
