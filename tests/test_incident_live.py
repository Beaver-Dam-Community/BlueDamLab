"""Exercise the browser-to-AWS bridge without invoking any AWS services."""

import json
import tempfile
import threading
import unittest
from contextlib import closing
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import Mock, patch

import lab
from incident import live
from incident.server import make_server
from incident.store import Workspace, Conflict
from test_incident import resolved
from test_iam_live import DeskRecords


class WebVerification(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.store = Workspace(self.root)
        first = self.store.state()
        first["draft"] = resolved(self.store.case)
        self.current = self.store.update("validate", first)
        self.payload = {"attempt": 1, "revision": 1, "confirm": True}
        self.aws = ("training", "ap-northeast-2")
        self.stack = Mock(region=self.aws[1])
        self.stack.name = "cdl-iam-live-000000000000"
        self.stack.request.return_value = {"Account": "000000000000",
                                           "Arn": "arn:aws:sts::000000000000:assumed-role/training/test"}
        self.stack.cleanup.return_value = {"stack": "DELETE_COMPLETE", "deleted": list(live.build()["Resources"])}
        mute = patch("incident.live.progress")
        mute.start()
        self.addCleanup(mute.stop)

    def execute(self, modify=None):
        run, state = self.store.reserve(self.current["attempt"], self.current["revision"], self.stack)
        cases = [("original", self.store.case["original"]), ("submission", state["draft"]["policy"])]
        desk = DeskRecords()
        desk.resources = live.build(cases)["Resources"]
        desk.records = {k: v for k, v in desk.records.items() if k.startswith(("case-0/", "case-1/"))}
        self.stack.invoke.side_effect = desk.invoke
        if modify:
            modify(desk)
        live.run(self.store, run, state, self.stack, cases)
        return Workspace(self.root).state()["live"]

    def test_web_requires_explicit_aws_options(self):
        with patch("incident.server.serve", return_value=0) as serve:
            self.assertEqual(lab.main(["web", "--aws-profile", self.aws[0],
                                       "--region", self.aws[1]], workspace=self.root), 0)
            serve.assert_called_once_with(self.root, 0, aws=self.aws)
        for profile, region in [("--debug", "us-east-1"), ("training", "--debug"), ("", "")]:
            with self.assertRaises(ValueError):
                live.check_options(profile, region)

    def test_measures_only_original_and_selected_revision(self):
        live_report = self.execute()
        self.assertEqual(live_report["phase"], "complete")
        result = live_report["result"]
        self.assertTrue(result["passed"])
        self.assertEqual((result["met"], result["matched"], result["total"]), (6, 12, 12))
        self.assertEqual(sum(c["before"] != c["aws"] for c in result["checks"]), 2)
        self.stack.cleanup.assert_called_once()
        with self.assertRaises(Conflict):
            self.store.reserve(1, 1, self.stack)
        edited = self.store.update("save", self.current)
        self.assertIsNone(edited["live"])

    def test_matching_aws_can_still_be_an_incorrect_submission(self):
        self.current["draft"]["policy"]["assignments"]["release-operator"].append("access-desk")
        self.current = self.store.update("validate", self.current)
        result = self.execute()["result"]
        self.assertEqual((result["matched"], result["met"]), (12, 5))
        self.assertFalse(result["passed"])

    def test_real_behavior_overrides_predicted_pass(self):
        def change(desk):
            desk.resources["ReleaseDeskRole"]["Properties"]["Policies"] = []
        result = self.execute(change)["result"]
        self.assertFalse(result["passed"])
        self.assertLess(result["matched"], 12)
        self.assertLess(result["met"], 6)

    def test_auth_failure_never_deploys_or_exposes_cli_output(self):
        self.stack.request.side_effect = RuntimeError("PRIVATE_DIAGNOSTICS")
        response = self.execute()
        self.assertEqual(response["phase"], "error")
        self.assertNotIn("PRIVATE_DIAGNOSTICS", json.dumps(response))
        self.stack.create.assert_not_called()
        self.stack.cleanup.assert_not_called()

    def test_incomplete_readback_still_cleans(self):
        def fail(desk):
            self.stack.invoke.side_effect = ValueError("missing observation")
        response = self.execute(fail)
        self.assertEqual(response["phase"], "error")
        self.assertIsNone(response["result"])
        self.stack.cleanup.assert_called_once()

    def test_cleanup_failure_blocks_new_deployments(self):
        self.stack.cleanup.side_effect = RuntimeError("not clean")
        self.assertEqual(self.execute()["phase"], "attention")
        with self.assertRaises(Conflict):
            self.store.reserve(1, 1, self.stack)
        with self.assertRaises(ValueError):
            self.store.acknowledge_cleanup("wrong-stack")
        self.store.acknowledge_cleanup(self.stack.name)
        state = self.store.state()
        self.assertEqual(state["live"]["phase"], "error")
        self.assertNotIn("result", state["live"])
        self.assertIsNone(self.store.update("restart", state)["live"])

    def test_pending_check_freezes_other_tabs_and_prevents_double_submission(self):
        with self.assertRaises(Conflict):
            self.store.reserve(1, 0, self.stack)
        self.store.reserve(1, 1, self.stack)
        for action in ("restart", "save", "validate"):
            with self.assertRaises(Conflict):
                self.store.update(action, self.current)
        with self.assertRaises(Conflict):
            self.store.reserve(1, 1, self.stack)

    def test_api_rejects_offline_unconfirmed_and_client_overrides(self):
        for options in (None, self.aws):
            with make_server(self.root, aws=options) as server, patch("incident.live.Stack") as factory:
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    host = f"127.0.0.1:{server.server_port}"
                    for data in (dict(self.payload, profile="other"), dict(self.payload, confirm=False),
                                 dict(self.payload, draft={}), dict(self.payload, revision=True)):
                        with closing(HTTPConnection(host, timeout=5)) as conn:
                            conn.request("POST", "/api/live", json.dumps(data),
                                         {"Origin": "http://" + host, "Content-Type": "application/json"})
                            self.assertEqual(conn.getresponse().status, 400 if options else 403)
                    factory.assert_not_called()
                finally:
                    server.shutdown()
                    thread.join()
