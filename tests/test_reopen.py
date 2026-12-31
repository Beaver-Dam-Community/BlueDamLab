"""From a downloaded grade to one editable check in a disposable demo."""

import io
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing, redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import lab
from incident import iam, trail
from incident.history import review_history
from incident.recovery import Recovery
from incident.reopen import open_snapshot
from incident.review import compare_grade
from incident.store import Workspace
from incident.trail import Trail


class ReportDemo(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="BlueDamLab report ")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.file = self.root / "local grade (1).json"
        self.demo = self.root / "temporary"
        self.demo.mkdir()

    def prepare(self, record):
        raw = json.dumps(record).encode()
        self.file.write_bytes(raw)
        self.assertEqual(open_snapshot(self.demo, self.file), record["scenario"])
        self.assertEqual(self.file.read_bytes(), raw)

    def test_iam_rebuilds_the_original_shift_and_rechecks_an_edit(self):
        case = iam.case_file(12346)
        draft = iam.initial(case)
        record = dict(scenario="iam-001", seed=case["seed"], draft=draft, report=iam.grade(case, draft),
                      attempt=9, revision=44, history=[dict(score=100)], note="an unrelated note")
        self.prepare(record)
        store = Workspace(self.demo, demo=True)
        first = store.state()
        self.assertEqual(first["seed"], 12346)
        self.assertEqual(first["draft"], draft)
        self.assertEqual(first["report"], record["report"])
        self.assertEqual((first["attempt"], first["revision"], len(first["history"])), (1, 1, 1))
        self.assertNotIn("note", first)
        first["draft"]["guardrail"] = "matrix"
        second = store.update("validate", first)
        self.assertEqual(second["report"]["score"], record["report"]["score"] + 10)
        self.assertEqual(second["previous"]["score"], record["report"]["score"])

    def recovery_copy(self, *, lost=False):
        store = Recovery(self.root / "original", demo=True)
        actions = [("cite", "EV-004"), ("choose", "r01"), ("copy", "local-r03")]
        if lost:
            actions.append(("remove", "local-r02"))
        for revision, (action, value) in enumerate(actions + [("grade", "")]):
            store.action(dict(action=action, attempt=1, revision=revision, value=value))
        return review_history({"s3-003": store}, dict(scenario="s3-003", attempt=1, revision=len(actions) + 1))["copy"]

    def test_s3_replay_copy_remains_editable_and_sets_the_first_comparison(self):
        record = self.recovery_copy()
        self.prepare(record)
        store = Recovery(self.demo, demo=True)
        start = store.view()
        self.assertEqual(start["replay"], record["replay"])
        self.assertTrue(compare_grade(record, start["report"])["matches"])
        store.action(dict(action="copy", value="local-r01", attempt=1, revision=1))
        store.action(dict(action="grade", value="", attempt=1, revision=2))
        pair = review_history({"s3-003": store}, dict(scenario="s3-003", attempt=1, baseline=1, current=3))
        self.assertEqual((pair["before"], pair["after"]), (60, 100))
        self.assertTrue(pair["passed"])

    def test_reopening_does_not_restore_removed_versions_or_external_environment(self):
        record = self.recovery_copy(lost=True)
        record.update(env=dict(bucket="ignored"), history=[dict(score=100)], attempt=7)
        self.prepare(record)
        state = Recovery(self.demo, demo=True).view()
        self.assertEqual(state["mode"], "local")
        self.assertNotIn("bucket", state["env"])
        self.assertNotIn("local-r02", [v["version"] for v in state["objects"]])
        self.assertEqual(len(state["history"]), 1)
        self.assertTrue(compare_grade(record, state["report"])["matches"])

    def test_trail_continues_the_verification_batch_without_fabricating_prior_history(self):
        store = Trail(self.root / "original", demo=True)
        draft = dict(store.state()["draft"], read=True, cause="read", event="EV-103")
        for revision in range(4):
            state = store.action(dict(action="grade", attempt=1, revision=revision, draft=draft))
        record = dict(state, schema="bluedamlab.trail.v2", scenario="trail-001", mode="local")
        self.prepare(record)
        store = Trail(self.demo, demo=True)
        first = store.state()
        self.assertEqual(first["batch"], 4)
        self.assertEqual(first["report"]["results"], state["report"]["results"])
        self.assertEqual(len(first["history"]), 1)
        second = store.action(dict(action="grade", attempt=1, revision=1, draft=draft))
        self.assertEqual((second["batch"], len(second["history"])), (5, 2))
        pair = review_history({"trail-001": store}, dict(scenario="trail-001", attempt=1, baseline=1, current=2))
        self.assertEqual(pair["batches"], [4, 5])
        fresh = store.action(dict(action="restart", attempt=1, revision=2, draft=None))
        grade = store.action(dict(action="grade", attempt=2, revision=0, draft=fresh["draft"]))
        self.assertEqual(grade["batch"], 1)
        self.assertNotIn("batchOffset", grade)

    def test_cli_opens_only_the_requested_local_case_and_removes_the_demo(self):
        record = self.recovery_copy()
        self.file.write_text(json.dumps(record), encoding="utf-8")
        roots = []

        def visit(server):
            root = server.store.db.parent
            roots.append(root)
            self.assertNotEqual(root, self.demo)
            self.assertEqual(Recovery(root).view()["report"]["score"], 60)
            self.assertIsNone(server.store.state()["report"])
            self.assertIsNone(Trail(root).state()["report"])
            raise KeyboardInterrupt

        with patch("incident.server.ThreadingHTTPServer.serve_forever", visit), redirect_stdout(io.StringIO()) as output:
            status = lab.main(["demo", "--from-report", str(self.file)], workspace=self.demo)
        self.assertEqual(status, 0)
        self.assertEqual(len(roots), 1)
        self.assertFalse(roots[0].exists())
        self.assertEqual(list(self.demo.iterdir()), [])
        self.assertIn("/s3-003", output.getvalue())
        self.assertIn("Ctrl+C discards", output.getvalue())
        self.assertEqual(json.loads(self.file.read_bytes()), record)

    def test_rejects_incomplete_or_mismatched_inputs_before_starting_a_server(self):
        record = self.recovery_copy()
        wrong = dict(record["report"], score=100)
        args = ["demo", "--from-report", str(self.file)]
        with patch("incident.server.make_server") as server, redirect_stderr(io.StringIO()):
            for data in (dict(record, mode="aws"), dict(record, report=wrong), dict(record, report=None),
                         dict(record, action="save"), dict(record, receipt={}), {}, [], None):
                self.file.write_text(json.dumps(data), encoding="utf-8")
                self.assertEqual(lab.main(args), 2)
            self.assertEqual(lab.main(["--workspace", str(self.demo), *args]), 2)
            with self.assertRaises(SystemExit):
                lab.main([*args, "--check"])
            server.assert_not_called()
        self.assertEqual(list(self.demo.iterdir()), [])

    def test_old_grades_without_case_identity_remain_review_only(self):
        case = iam.case_file()
        draft = iam.initial(case)
        audit = trail.blank(trail.case_file(0))
        examples = (
            (dict(scenario="iam-001", draft=draft, report=iam.grade(case, draft)), "shift seed"),
            (dict(scenario="trail-001", schema="bluedamlab.trail.v1", mode="local", draft=audit,
                  seed=0, report=trail.evaluate(0, audit, 0)), "verification batch"),
        )
        for record, reason in examples:
            self.file.write_text(json.dumps(record), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, reason):
                open_snapshot(self.demo, self.file)
            self.assertEqual(list(self.demo.iterdir()), [])

    def test_continue_replayed_batches_after_an_unreadable_history(self):
        draft = trail.blank(trail.case_file(12))
        self.prepare(dict(scenario="trail-001", mode="local", schema="bluedamlab.trail.v2", seed=12,
                          draft=draft, batch=7, report=trail.evaluate(12, draft, 7)))
        store = Trail(self.demo, demo=True)
        for revision in (1, 2):
            store.action(dict(action="grade", attempt=1, revision=revision, draft=draft))
        with closing(sqlite3.connect(store.db)) as db, db:
            state = store._read(db)
            db.execute("UPDATE shifts SET data=?", (json.dumps(dict(state, history="damaged")),))
        self.assertTrue(store.state()["needsReview"])
        next_check = store.action(dict(action="grade", attempt=1, revision=3, draft=draft))
        self.assertEqual(next_check["batch"], 10)
        self.assertEqual([entry["number"] for entry in next_check["history"]], [4])
        self.assertEqual(store.state()["report"], next_check["report"])

    def test_unavailable_temporary_database_stops_before_a_server_opens(self):
        with patch("incident.reopen.open_snapshot", side_effect=sqlite3.OperationalError("busy")), \
                patch("incident.server.make_server") as server, redirect_stderr(io.StringIO()) as error:
            self.assertEqual(lab.main(["demo", "--from-report", str(self.file)]), 2)
        self.assertIn("temporary folder", error.getvalue())
        server.assert_not_called()

    def test_existing_data_is_never_a_replay_target(self):
        marker = self.demo / "keep"
        marker.write_text("original", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "empty temporary"):
            open_snapshot(self.demo, self.file)
        self.assertEqual(list(self.demo.iterdir()), [marker])
        self.assertEqual(marker.read_bytes(), b"original")
