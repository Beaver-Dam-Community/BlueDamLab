"""Shift replay, console lifecycle and real transport routing without AWS credentials."""

import io
import json
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import patch

import lab
from incident import iam, evidence, console_iam
from incident.console import ConsoleWorkspace
from incident.server import make_server
from incident.store import Workspace, Conflict


class ShiftTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def test_variations(self):
        actors, tickets, hours, assignments = set(), set(), set(), set()
        for seed in range(1, 65):
            case = iam.case_file(seed)
            self.assertEqual(case, iam.case_file(seed))
            event, sources = iam.investigate(case, iam.load_grader(iam.FOLDER))
            refs = evidence.contributing(case, event, sources)
            self.assertEqual(len(refs), 2)
            self.assertEqual(len(case["desk"]["versions"]), 5)
            self.assertTrue(set(refs) <= {r["ref"] for r in case["desk"]["receipts"]})
            self.assertEqual(sum(r["ref"] == event["id"] for r in case["desk"]["versions"]), 1)
            self.assertEqual(event["record"]["userIdentity"]["sessionContext"]["sessionIssuer"]["userName"],
                             case["roles"][event["role"]])
            actors.add(event["role"])
            hours.add(event["time"])
            tickets.add(case["handover"]["id"])
            assignments.add(tuple(len(names) for names in case["original"]["assignments"].values()))
            self.assertEqual(iam.grade(case, iam.initial(case))["score"], 25)
            resources = console_iam.template(case)["Resources"]
            aliases = console_iam.aliases(case)
            for role, logical in console_iam.DESKS.items():
                self.assertCountEqual(resources[logical + "Role"]["Properties"]["ManagedPolicyArns"],
                                      [{"Ref": aliases[n]} for n in case["original"]["assignments"][role]])
        self.assertEqual(len(actors), 2)
        self.assertGreater(len(hours), 50)
        self.assertGreater(len(tickets), 50)
        self.assertEqual(len(assignments), 3)
        for seed in (None, -1, 2**31, True, "0"):
            with self.assertRaises(ValueError):
                iam.case_file(seed)

    def test_reopen_and_review(self):
        with patch("incident.store.secrets.randbelow", side_effect=[20, 41]):
            ws = Workspace(self.root, seed=None)
            state = ws.update("validate", ws.state())
            self.assertEqual(state["seed"], 21)
            self.assertEqual(Workspace(self.root, seed=None).case, ws.case)
            report = self.root / "review.json"
            report.write_text(json.dumps(dict(scenario="iam-001", seed=state["seed"], draft=state["draft"])))
            with redirect_stdout(io.StringIO()) as output:
                self.assertEqual(lab.main(["review", str(report), "--json"], workspace=self.root), 1)
            self.assertEqual(json.loads(output.getvalue())["score"], 25)
            updated = ws.update("validate", state)
            self.assertEqual(updated["previous"]["checks"], state["report"]["checks"])
            fresh = ws.update("restart", updated)
            self.assertIsNone(fresh["previous"])
            self.assertEqual(fresh["seed"], 42)
            self.assertEqual(fresh["draft"], iam.initial(ws.case))
            with self.assertRaises(Conflict):
                ws.update("save", updated)

    def test_timer_and_restore(self):
        ws = ConsoleWorkspace(self.root, ("training", "ap-northeast-2"), seed=23)
        env = dict(phase="ready", region="ap-northeast-2", stack="cdl-test")
        ws._checkpoint(env)
        params = dict(action="timer", attempt=1, revision=0, minutes=30, confirm=True)
        for minutes in (1, True, "60", -1):
            with self.assertRaises(ValueError):
                ws.start(dict(params, minutes=minutes))
        with patch("incident.console.time", return_value=100):
            scheduled = ws.start(params)
        self.assertEqual(scheduled["console"]["expires"], 1900)
        with patch.object(ws, "start") as start:
            with patch("incident.console.time", return_value=1899):
                ws.expire()
                start.assert_not_called()
            with patch("incident.console.time", return_value=1900):
                ws.expire()
                start.assert_called_once_with(dict(action="delete", attempt=1, revision=1, confirm=True))
        ws.start(dict(params, minutes=0, revision=1))
        with patch.object(ws, "start") as start:
            ws.expire()
            start.assert_not_called()
        with self.assertRaises(Conflict):
            ws.start(dict(action="delete", attempt=1, revision=1, confirm=True))
        restore = dict(action="restore", attempt=1, revision=2, confirm=True)
        with self.assertRaises(Conflict):
            ws.start(restore)
        ws._checkpoint(dict(env, phase="deleted"))
        with self.assertRaises(Conflict):
            ws.start(restore)
        ws._checkpoint(dict(env, phase="deleted", cleanup={"stack":"DELETE_COMPLETE"}))
        initial, stack, new, action = ws._reserve(restore)
        self.assertEqual(action, "create")
        self.assertNotEqual(new["stack"], env["stack"])
        self.assertEqual(initial["draft"]["policy"], ws.case["original"])
        self.assertEqual(initial["seed"], 23)
        self.assertEqual(stack.build(), console_iam.template(ws.case))

    def test_identity_route(self):
        server = make_server(self.root, aws=("cdl-iam001", "ap-northeast-2"), console=True)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        host = f"127.0.0.1:{server.server_port}"
        with patch("incident.console.Stack.request") as sts:
            for arn, expected in (("arn:aws:sts::000000000000:assumed-role/CDL-IAM001-Operator/lab", 200),
                                  ("arn:aws:iam::000000000000:root", 400)):
                sts.return_value = {"Arn": arn, "Account": "000000000000"}
                conn = HTTPConnection(host, timeout=5)
                conn.request("POST", "/api/preflight", "{}", headers={
                    "Origin":"http://"+host, "Content-Type":"application/json"})
                response = conn.getresponse()
                self.assertEqual(response.status, expected)
                self.assertNotIn(arn.encode(), response.read())
                conn.close()
        self.assertEqual(server.store.state()["console"]["phase"], "idle")
