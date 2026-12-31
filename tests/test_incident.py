"""Regression tests for the single-case experience, including local persistence."""

import io
import json
import sqlite3
import tempfile
import threading
import unittest
from contextlib import closing, redirect_stdout
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import patch

import lab
from verify_iam_aws import OPERATIONS
from incident import iam
from incident.server import dashboard, make_server
from incident.store import Conflict, Workspace


def resolved(case):
    draft = iam.initial(case)
    draft.update(event="EV-004", citations=["CM-02", "CM-03"], sources=["access-desk", "shift-handover"], guardrail="matrix")
    draft["policy"]["policies"]["shift-handover"] = ["view-status"]
    draft["policy"]["assignments"]["release-operator"].remove("access-desk")
    return draft


class IncidentScoring(unittest.TestCase):
    def setUp(self):
        self.case = iam.case_file()
        self.fix = resolved(self.case)

    def score(self, draft):
        result = iam.grade(self.case, draft)
        self.assertEqual(result["passed"], result["score"] == 100)
        self.assertEqual(sum(c["max"] for c in result["categories"]), 100)
        return result["score"]

    def test_incident_objects_match_the_iam_verification_fixtures(self):
        ops = {key: ("s3:" + value["action"], "arn:aws:s3:::" + self.case["bucket"] + "/" + value["key"])
               for key, value in self.case["operations"].items()}
        self.assertEqual(ops, OPERATIONS)

    def test_original_is_independent_of_repair(self):
        self.assertEqual(self.score(iam.initial(self.case)), 25)
        self.assertEqual(self.score(self.fix), 100)
        report = iam.grade(self.case, self.fix)
        self.assertEqual(len(report["checks"]), 6)
        observed = [c for c in report["checks"] if c["events"] == ["EV-004"]]
        self.assertEqual(len(observed), 1)
        self.assertCountEqual(observed[0]["before"], self.fix["sources"])
        self.assertEqual(observed[0]["after"], [])
        self.assertEqual(sum(not c["events"] for c in report["checks"]), 2)

    def test_synthetic_trail_and_report(self):
        trail = self.case["trail"]
        self.assertEqual(len(trail), 17)
        self.assertEqual(len(set(e["record"]["eventID"] for e in trail)), 17)
        self.assertEqual(len(self.case["changes"]), 6)
        self.assertTrue(any(e["decision"] == "deny" for e in trail))
        for ids in [[], ["CM-02"], ["CM-03", "CM-06"], ["CM-02", "CM-03", "CM-05"]]:
            partial = iam.grade(self.case, dict(self.fix, citations=ids))
            self.assertEqual(partial["score"], 95)
            self.assertNotIn("analysis", partial)
        for ids in [["EV-004"], ["CM-02", "CM-02"], ["CM-99"]]:
            with self.assertRaises(ValueError):
                iam.grade(self.case, dict(self.fix, citations=ids))
        self.assertEqual(self.score(dict(self.fix, event="CT-02")), 80)
        report = iam.grade(self.case, self.fix)["analysis"]
        self.assertEqual([e["id"] for e in report["timeline"]], ["CM-02", "CM-03", "EV-004"])
        self.assertEqual(len(report["edits"]), 3)
        self.assertEqual(len(report["closed"]), 2)

    def test_alternative_policy_structure(self):
        policy = self.fix["policy"]
        policy["policies"]["shift-handover"] = []
        for role, name in (("release-operator", "release-desk"), ("access-owner", "access-desk")):
            policy["assignments"][role] = [name]
            policy["policies"][name].append("view-status")
        self.assertEqual(self.score(self.fix), 100)
        policy["policies"]["shift-handover"] = ["publish-release", "update-access"]
        self.assertEqual(self.score(self.fix), 90)

    def test_correct_policy_alone_cannot_resolve_case(self):
        self.assertEqual(self.score(dict(self.fix, event="EV-001")), 80)
        self.assertEqual(self.score(dict(self.fix, sources=["access-desk"])), 90)
        self.assertEqual(self.score(dict(self.fix, guardrail="replay")), 90)
        self.assertEqual(self.score(dict(self.fix, citations=[])), 95)
        self.assertEqual(self.score(dict(self.fix, citations=["CM-03", "CM-05"])), 95)
        self.assertEqual(self.score(dict(self.fix, event="CT-02")), 80)

    def test_partial_repair_and_service_loss(self):
        assignments = self.fix["policy"]["assignments"]
        assignments["release-operator"].append("access-desk")
        self.assertEqual(self.score(self.fix), 80)
        assignments.update({"release-operator": [], "access-owner": []})
        self.assertEqual(self.score(self.fix), 75)

    def test_unobserved_write_is_tested(self):
        self.fix["policy"]["assignments"]["access-owner"].append("release-desk")
        self.assertEqual(self.score(self.fix), 85)

    def test_reject_malformed_inputs(self):
        for invalid in (None, {}, dict(self.fix, event="EV-008"), dict(self.fix, policy={}),
                        dict(self.fix, sources=["access-desk"] * 2), dict(self.fix, guardrail="bad")):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                iam.grade(self.case, invalid)
        next(e for e in self.case["events"] if e["id"] == "EV-001")["decision"] = "deny"
        with self.assertRaisesRegex(ValueError, "disagree"):
            iam.grade(self.case, self.fix)


class IncidentWorkspace(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_resume_revision_and_restart(self):
        store = Workspace(self.root)
        first = store.state()
        first["draft"] = resolved(store.case)
        graded = store.update("validate", first)
        self.assertEqual(graded, Workspace(self.root).state())
        self.assertTrue(graded["report"]["passed"])
        with self.assertRaises(Conflict):
            store.update("save", first)
        graded["draft"]["event"] = ""
        edited = store.update("save", graded)
        self.assertIsNone(edited["report"])
        self.assertEqual(edited["history"][0]["score"], 100)
        reset = store.update("restart", edited)
        self.assertEqual(reset["attempt"], 2)
        self.assertEqual(reset["draft"], iam.initial(store.case))
        self.assertEqual(reset["history"], [])
        with self.assertRaises(Conflict):
            store.update("restart", first)

    def test_review_recalculates_even_when_saved_score_disagrees(self):
        path = self.root / "report.json"
        draft = resolved(iam.case_file())
        for event, expected, status in (("EV-004", 100, 0), ("EV-003", 80, 1)):
            draft["event"] = event
            path.write_text(json.dumps({"scenario": "iam-001", "draft": draft,
                                        "report": {"score": 42}}), encoding="utf-8")
            with redirect_stdout(io.StringIO()) as out:
                code = lab.main(["review", str(path), "--json"], workspace=self.root)
            self.assertEqual(code, status)
            self.assertEqual(json.loads(out.getvalue())["score"], expected)

    def test_legacy_draft_and_export_need_new_citations(self):
        store = Workspace(self.root)
        draft = resolved(store.case)
        del draft["citations"]
        with sqlite3.connect(store.db) as db:
            db.execute("UPDATE attempt SET draft=?", (json.dumps(draft),))
        db.close()
        current = store.state()
        self.assertEqual(current["draft"], dict(draft, citations=[]))
        path = self.root / "previous.json"
        path.write_text(json.dumps({"scenario": "iam-001", "draft": draft}), encoding="utf-8")
        with redirect_stdout(io.StringIO()) as out:
            status = lab.main(["review", str(path), "--json"], workspace=self.root)
        self.assertEqual(status, 1)
        self.assertEqual(json.loads(out.getvalue())["score"], 95)

    def test_dashboard_distinguishes_cloud_modes_and_keeps_identifiers_private(self):
        state = dict(attempt=2, revision=4, history=[{"score": 100}], report=None)
        env = dict(phase="ready", account="private", bucket="private", region="private")
        iam = dict(state, seed=5, console=env, draft="private")
        s3 = dict(state, mode="aws", env=env, report={"score": 0, "inventory": "private"})
        view = dashboard(iam, s3, True)
        self.assertNotIn("private", json.dumps(view))
        self.assertEqual(view["iam"], dict(mode="aws", phase="ready", score=None, attempt=2,
                                           edited=True, recheck=True, seed=5))
        self.assertEqual(view["s3"]["score"], 0)
        self.assertFalse(view["s3"]["recheck"])
        del iam["console"]
        self.assertEqual(dashboard(iam, s3, True)["iam"]["mode"], "verify")

    def test_incomplete_bundle_is_reported_before_opening_practice(self):
        static = self.root / "incomplete"
        static.mkdir()
        assets = static / "assets"
        assets.mkdir()
        files = {
            static / "index.html": b'<link href="/assets/ui.css"><script src="/assets/ui.js"></script>',
            assets / "ui.css": b'body{margin:0}',
            assets / "ui.js": b'console.log("demo")',
        }
        for path, data in files.items():
            path.write_bytes(data)
        workspace = self.root / "unused"
        with patch("incident.server.STATIC", static):
            for path, data in files.items():
                for missing in (True, False):
                    with self.subTest(path=path.name, missing=missing):
                        if missing:
                            path.unlink()
                        else:
                            path.write_bytes(b"")
                        try:
                            with self.assertRaisesRegex(ValueError, "Extract a complete") as error:
                                with make_server(workspace):
                                    self.fail("An incomplete interface should not launch")
                            self.assertIn(path.name, str(error.exception))
                            self.assertFalse(workspace.exists())
                        finally:
                            path.write_bytes(data)

    def test_browser_rebuild_keeps_the_running_servers_bundle_together(self):
        static = self.root / "static"
        static.mkdir()
        html = static / "index.html"
        script = static / "before.js"
        html.write_bytes(b'<html lang="en"><script src="/before.js"></script></html>')
        script.write_bytes(b'original')
        with patch("incident.server.STATIC", static):
            server = make_server(self.root, demo=True)
        self.addCleanup(server.server_close)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        html.write_bytes(b'<html lang="en"><script src="/after.js"></script></html>')
        script.rename(static / "after.js")

        def fetch(path):
            conn = HTTPConnection("127.0.0.1", server.server_port, timeout=5)
            self.addCleanup(conn.close)
            conn.request("GET", path)
            response = conn.getresponse()
            self.assertEqual(response.status, 200)
            return response.read()

        page = fetch("/")
        self.assertIn(b"data-demo=", page)
        self.assertIn(b"/before.js", page)
        for route in ("/iam-001", "/s3-003", "/trail-001"):
            self.assertEqual(fetch(route), page)
        self.assertEqual(fetch("/before.js"), b"original")

    def test_local_api(self):
        server = make_server(self.root)
        self.addCleanup(server.server_close)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        host = f"127.0.0.1:{server.server_port}"

        def request(path, expected, data=None, **headers):
            conn = HTTPConnection(host, timeout=5)
            self.addCleanup(conn.close)
            if data is None:
                conn.request("GET", path, headers=headers)
            else:
                headers.setdefault("Content-Type", "application/json")
                headers.setdefault("Origin", "http://" + host)
                conn.request("POST", path, json.dumps(data), headers=headers)
            response = conn.getresponse()
            self.assertEqual(response.status, expected)
            return response.read()

        self.assertIn(b'id="root"', request("/", 200))
        for route in ("/iam-001", "/s3-003"):
            self.assertIn(b'id="root"', request(route, 200))
        request("/api/dashboard", 403, Host="example.invalid")
        before = json.loads(request("/api/dashboard", 200))
        self.assertFalse(before["iam"]["edited"])
        self.assertEqual(before["s3"], dict(mode="local", phase="local", attempt=1, revision=0, edited=False,
                                            recheck=False, score=None))
        request("/api/incident", 403, Host="example.invalid")
        state = json.loads(request("/api/incident", 200))["state"]
        request("/api/save", 403, state, Origin="https://example.invalid")
        request("/api/save", 400, dict(state, draft=None))
        request("/api/save", 413, dict(state, extra="x" * 33000))
        report = json.loads(request("/api/validate", 200, state))["report"]
        self.assertEqual(report["score"], 25)
        after = json.loads(request("/api/dashboard", 200))
        self.assertEqual(after["iam"]["score"], 25)
        self.assertEqual(after["s3"], before["s3"])
        request("/api/save", 409, state)

        # The comparison endpoint is stateless, even for two large reports.
        download = dict(scenario="iam-001", seed=state["seed"], draft=state["draft"], report=report)
        raw = json.dumps(download)
        with closing(HTTPConnection(host, timeout=5)) as client:
            client.request("GET", "/api/dashboard")
            reply = client.getresponse()
            scope = {"X-Lab-Workspace": reply.getheader("X-Lab-Workspace")}
            reply.read()
        single = {"report": raw}
        request("/api/review", 403, single)
        request("/api/review", 403, single, Origin="https://example.invalid", **scope)
        request("/api/review", 409, single, **{"X-Lab-Workspace": "other"})
        for invalid in ([], {}, dict(single, extra=1), {"report": " " * 262145}, {"report": download},
                        {"report": "文" * 100000}, {"report": '{"seed":0,' + raw[1:]},
                        {"report": json.dumps(dict(download, mode="aws"))}):
            request("/api/review", 400, invalid, **scope)
        single = json.loads(request("/api/review", 200, {"report": raw + " " * 40000}, **scope))
        self.assertEqual(single["score"], 25)
        self.assertTrue(single["comparison"]["matches"])
        self.assertNotIn("draft", single)
        pair = dict(baseline=raw, current=raw + " " * 33000)
        request("/api/compare", 403, pair, Origin="https://example.invalid")
        request("/api/compare", 409, pair, **{"X-Lab-Workspace": "different"})
        result = json.loads(request("/api/compare", 200, pair))
        self.assertEqual(result["changes"], [])
        self.assertEqual(result["after"], 25)
        altered = json.dumps(dict(download, report=dict(report, score=100)))
        mismatch = json.loads(request("/api/compare", 200, dict(pair, baseline=altered)))
        self.assertEqual(mismatch, {"status": "mismatch", "differences": {"baseline": ["score"]}})
        for invalid in ([], {}, dict(pair, current=download), dict(pair, current=" " * 262145),
                        dict(pair, current=json.dumps(dict(download, mode="aws"))),
                        dict(pair, current='{"seed":0,' + raw[1:])):
            request("/api/compare", 400, invalid)
        self.assertEqual(json.loads(request("/api/dashboard", 200)), after)
