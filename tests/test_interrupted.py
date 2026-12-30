"""Offline replay, stale grade handling and workspace isolation."""

import json
import sqlite3
import tempfile
import threading
import unittest
from contextlib import closing
from http.client import HTTPConnection
from pathlib import Path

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
        for state in (self.iam.update("validate", views[0]), self.action("grade"),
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
