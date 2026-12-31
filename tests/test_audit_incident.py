"""Offline regression checks for the TRAIL-001 incident workspace."""
import io
import json
import tempfile
import threading
import unittest
from contextlib import redirect_stderr, redirect_stdout
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import patch

import lab
from incident.server import make_server
from incident.store import Conflict
from incident.trail import Trail, blank, case_file, evaluate, replay, review


def solved(seed):
    case = case_file(seed)
    event = case["source"][2 if seed % 3 == 1 else 3]
    return dict(event=event["eventID"], cause=("read", "write", "path")[seed % 3],
                prefix=case["target"], management=True, read=True, write=True)


class AuditGrading(unittest.TestCase):
    def test_each_check_rotates_only_the_verification_batch(self):
        for seed in (*range(9), 2**31 - 1):
            answer = solved(seed)
            first = case_file(seed)
            ids = {r["eventID"] for r in first["source"]}
            prior = None
            for number in range(1, 14):
                case = case_file(seed, number)
                self.assertEqual(case["source"], first["source"])
                grade = evaluate(seed, answer, number)
                self.assertEqual(grade["score"], 100)
                rows = grade["results"]
                self.assertEqual(len(rows), 6)
                self.assertEqual(sum(r["recorded"] for r in rows), 4)
                self.assertTrue(all(r["expected"] == r["recorded"] for r in rows))
                events = [r["event"] for r in rows]
                self.assertEqual(events, case["probes"])
                self.assertEqual(len({r["eventID"] for r in events} - ids), 6)
                ids.update(r["eventID"] for r in events)
                order = [r["actor"] for r in events]
                self.assertNotEqual(order, prior)
                prior = order
                wide = dict(answer, prefix=case["target"][:-1])
                self.assertEqual(evaluate(seed, wide, number)["score"], 70)

    def test_legacy_grade_and_new_scope_diagnostics(self):
        answer = solved(0)
        target = answer["prefix"]
        legacy = dict(schema="bluedamlab.trail.v1", mode="local", seed=0, draft=dict(answer, prefix=target[:-1]))
        self.assertIn("tomorrow's files", review(legacy)["checks"][-1]["detail"])
        for prefix, detail in [(target[:-1], "trailing slash"), (target + "north/", "too narrow"),
                               ("arn:aws:s3:::", "too broad"), ("", "empty"), (target.upper(), "case-sensitive"),
                               (target + "*", "literally"), ("other", "does not match")]:
            checks = evaluate(0, dict(answer, prefix=prefix))["checks"]
            self.assertIn(detail, checks[-1]["detail"])
        for action in ("read", "write"):
            grade = evaluate(0, dict(answer, **{action: False}))
            missed, = [r for r in grade["checks"] if not r["passed"]]
            self.assertIn("off", missed["detail"])
        numbered = dict(legacy, schema="bluedamlab.trail.v2")
        with self.assertRaises(ValueError):
            review(numbered)
        for bad in (None, 0, -1, 1.5, True, "2", 2**31):
            with self.assertRaises(ValueError):
                review(dict(numbered, batch=bad))

    def test_feedback_distinguishes_intentional_omissions_and_late_findings(self):
        answer = solved(1)
        for event, reason in [("", "Select"), ("EV-100", "already reached"), ("EV-101", "intentional"),
                              ("EV-104", "intentional"), ("EV-105", "earlier")]:
            report = evaluate(1, dict(answer, event=event, cause="delivery"))
            self.assertEqual(report["score"], 80)
            self.assertIn(reason, report["checks"][0]["detail"])
            self.assertIn("UpdateTrail", report["checks"][1]["detail"])

    def test_all_desk_and_fault_combinations_use_independent_new_records(self):
        for seed in [*range(9), 12345, 2**31 - 1]:
            with self.subTest(seed=seed):
                case = case_file(seed)
                initial = blank(case)
                source = replay(initial, case["source"])
                answer = solved(seed)
                self.assertFalse(next(r["recorded"] for r in source if r["event"]["eventID"] == answer["event"]))
                self.assertFalse(evaluate(seed, initial)["passed"])
                result = evaluate(seed, answer)
                self.assertEqual(result["score"], 100)
                self.assertTrue(result["passed"])
                self.assertEqual(sum(c["max"] for c in result["checks"]), 100)
                self.assertEqual([r["recorded"] for r in result["results"]], [True, False, True, True, False, True])
                self.assertTrue({e["eventID"] for e in case["source"]}.isdisjoint(
                    r["event"]["eventID"] for r in result["results"]))
                self.assertEqual(source, replay(initial, case["source"]))

    def test_diagnosis_and_future_scope_are_independent_of_visible_delivery(self):
        answer = solved(0)
        def score(**changes):
            return evaluate(0, dict(answer, **changes))["score"]
        self.assertEqual(score(event="", cause=""), 80)
        self.assertEqual(score(cause="delivery"), 90)
        self.assertEqual(score(event="EV-101"), 90)
        self.assertEqual(score(read=False), 85)
        self.assertEqual(score(write=False), 85)
        self.assertEqual(score(management=False), 90)
        self.assertEqual(score(prefix=answer["prefix"][:-1]), 70)
        self.assertEqual(score(prefix="arn:aws:s3:::"), 60)
        self.assertEqual(score(prefix=answer["prefix"] + "north/"), 50)
        self.assertEqual(score(prefix=answer["prefix"] + "*"), 50)
        self.assertEqual(score(prefix=""), 50)
        self.assertEqual(score(prefix=answer["prefix"].upper()), 50)

    def test_malformed_or_self_assigned_grades_are_rejected(self):
        for patch_data in ({"cause": "other"}, {"read": 1}, {"management": 0}, {"prefix": None},
                           {"prefix": "a" * 201}, {"prefix": "a\nb"}, {"score": 100}, {"event": "EV-999"}):
            with self.subTest(patch_data=patch_data), self.assertRaises(ValueError):
                evaluate(0, dict(solved(0), **patch_data))
        for bad_seed in (True, -1, None, 2**31):
            with self.assertRaises(ValueError):
                evaluate(bad_seed, solved(0))


class AuditWorkspace(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.session = Trail(self.root, demo=True)

    def act(self, draft, action="save", **changes):
        state = self.session.state()
        payload = dict(attempt=state["attempt"], revision=state["revision"], action=action, draft=draft)
        return self.session.action(dict(payload, **changes))

    def test_resume_stale_revision_and_restart(self):
        draft = solved(0)
        grade = self.act(draft, "grade")
        self.assertEqual(grade["report"]["score"], 100)
        self.assertEqual(Trail(self.root).state()["report"], grade["report"])
        self.assertEqual(self.act(draft)["revision"], grade["revision"])
        edit = self.act(dict(draft, read=False))
        self.assertIsNone(edit["report"])
        self.assertEqual(edit["history"][0]["score"], 100)
        self.assertEqual(grade["baseline"], edit["baseline"])
        with self.assertRaises(Conflict):
            self.act(draft, revision=grade["revision"])
        with self.assertRaises(Conflict):
            self.act(draft, attempt=True)
        with self.assertRaises(ValueError):
            self.act(draft, "restart")
        fresh = self.act(None, "restart")
        self.assertEqual((fresh["attempt"], fresh["revision"], fresh["history"]), (2, 0, []))
        self.assertNotEqual(fresh["seed"] % 3, grade["seed"] % 3)
        self.assertEqual(fresh["draft"], blank(case_file(fresh["seed"])))
        with self.assertRaises(Conflict):
            self.act(draft, attempt=1)

    def test_documented_demo_can_be_solved_from_the_receipts(self):
        view = self.session.view(self.session.state())
        self.assertEqual(view["desk"], "Claims")
        item = view["baseline"][3]
        self.assertEqual(item["event"]["eventID"], "EV-103")
        self.assertEqual(item["event"]["eventTime"], "09:10:00")
        self.assertFalse(item["recorded"])
        answer = dict(view["draft"], event="EV-103", cause="read", read=True)
        grade = self.act(dict(answer, prefix=view["target"][:-1]), "grade")
        self.assertEqual(grade["report"]["score"], 70)
        final = self.act(answer, "grade")
        self.assertEqual(final["report"]["score"], 100)
        self.assertEqual(final["baseline"], view["baseline"])
        self.assertEqual([grade["batch"], final["batch"]], [1, 2])
        self.assertEqual(Trail(self.root).state()["report"], final["report"])
        for state in (grade, final):
            exported = dict(state, schema="bluedamlab.trail.v2", mode="local")
            self.assertEqual(review(exported), {k: v for k, v in state["report"].items() if k != "checked"})
        self.assertIsNone(Trail._checked(dict(final, batch=1))["report"])
        with self.assertRaises(Conflict):
            self.act(answer, "grade", revision=grade["revision"])
        self.assertEqual(self.act(answer, "grade")["batch"], 3)
        self.act(None, "restart")
        self.assertEqual(self.act(self.session.state()["draft"], "grade")["batch"], 1)

    def test_cli_recomputes_the_export_instead_of_trusting_points(self):
        path = self.root / "report.json"
        record = dict(self.act(solved(0), "grade"), scenario="trail-001", mode="local", schema="bluedamlab.trail.v1")
        for read, score in ((True, 100), (False, 85)):
            record["draft"]["read"] = read
            path.write_text(json.dumps(record), encoding="utf-8")
            with redirect_stdout(io.StringIO()) as out:
                self.assertEqual(lab.main(["review", str(path), "--json"]), int(score != 100))
            self.assertEqual(json.loads(out.getvalue())["score"], score)
        record["mode"] = "aws"
        path.write_text(json.dumps(record), encoding="utf-8")
        with redirect_stderr(io.StringIO()):
            self.assertEqual(lab.main(["review", str(path)]), 2)

    def test_direct_route_rejects_cloud_options_and_keeps_the_classic_editor(self):
        with patch("incident.server.serve", return_value=0) as serve:
            self.assertEqual(lab.main(["web", "trail-001"], workspace=self.root), 0)
            serve.assert_called_once_with(self.root, 0, audit=True)
            with redirect_stderr(io.StringIO()):
                for arg in (["--region", "x"], ["--aws-profile", "training"], ["--aws-console"]):
                    self.assertEqual(lab.main(["web", "trail-001", *arg]), 2)
            self.assertEqual(serve.call_count, 1)
        with patch("practice_web.serve", return_value=0) as classic:
            self.assertEqual(lab.main(["web", "--classic", "trail-001"]), 0)
            self.assertEqual(classic.call_args.kwargs["scenario"], "trail-001")

    def test_local_server_isolates_attempts_and_reports_only_summary_on_dashboard(self):
        server = make_server(self.root, demo=True)
        self.addCleanup(server.server_close)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        self.addCleanup(worker.join)
        self.addCleanup(server.shutdown)

        def call(path, status=200, payload=None):
            host = f"127.0.0.1:{server.server_port}"
            conn = HTTPConnection(host, timeout=5)
            self.addCleanup(conn.close)
            if payload is None:
                conn.request("GET", path)
            else:
                conn.request("POST", path, json.dumps(payload), {"Content-Type": "application/json",
                                                               "Origin": "http://" + host})
            response = conn.getresponse()
            self.assertEqual(response.status, status)
            data = response.read()
            return json.loads(data) if path.startswith("/api/") else data

        self.assertIn(b'data-demo=', call("/trail-001"))
        start = call("/api/dashboard")
        self.assertFalse(start["trail"]["edited"])
        self.assertNotIn("draft", start["trail"])
        self.assertNotIn("probes", call("/api/trail"))
        payload = dict(action="grade", attempt=1, revision=0, draft=solved(0))
        call("/api/trail", 400, dict(payload, action="deploy"))
        graded = call("/api/trail", 200, payload)
        self.assertEqual(graded["report"]["score"], 100)
        call("/api/trail", 409, payload)
        end = call("/api/dashboard")
        self.assertEqual(end["trail"]["score"], 100)
        self.assertEqual(start["s3"], end["s3"])
        self.assertEqual(start["iam"], end["iam"])
