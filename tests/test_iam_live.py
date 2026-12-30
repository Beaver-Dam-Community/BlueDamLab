"""No network calls. Exercise the live runner with independent S3 readbacks."""

import io
import json
import unittest
from contextlib import redirect_stdout
from unittest.mock import Mock, patch

import verify_iam_live as live


class DeskRecords:
    def __init__(self):
        self.resources = live.build()["Resources"]
        self.records = {live.path(i, duty): "seed" for i in range(7) for duty in live.DUTIES}

    def invoke(self, logical, operation):
        if logical == "Auditor":
            return dict(self.records)
        actor = next(role for role, name in live.DESKS.items() if name == logical)
        policies = self.resources[logical + "Role"]["Properties"]["Policies"]
        grants = {(action, arn["Fn::Join"][1][-1]) for policy in policies
                  for statement in policy["PolicyDocument"]["Statement"]
                  for action in statement["Action"] for arn in statement["Resource"]}
        results = {}
        for key in self.records:
            action = "s3:GetObject" if key.endswith("/status.json") else "s3:PutObject"
            allowed = (action, key) in grants
            results[key] = "OK" if allowed else "AccessDenied"
            if allowed and action == "s3:PutObject":
                self.records[key] = actor
        return {"actor": actor, "results": results}


class LiveIamTest(unittest.TestCase):
    def test_default_is_offline_and_roles_are_scoped(self):
        output = io.StringIO()
        with patch("sys.argv", ["verify_iam_live.py"]), patch("subprocess.run") as cmd, redirect_stdout(output):
            self.assertEqual(live.main(), 0)
        cmd.assert_not_called()
        resources = json.loads(output.getvalue())["Resources"]
        self.assertEqual(len(resources), 7)
        self.assertNotIn("BucketName", resources["Records"]["Properties"])
        self.assertNotIn("LifecycleConfiguration", resources["Records"]["Properties"])
        for name in ("ReleaseDesk", "AccessDesk", "Auditor"):
            function = resources[name]["Properties"]
            self.assertEqual(function["Role"]["Fn::GetAtt"], [name + "Role", "Arn"])
            compile(function["Code"]["ZipFile"], "index.py", "exec")
            role = resources[name + "Role"]["Properties"]
            self.assertNotIn("*", json.dumps(role))
            self.assertNotIn("ManagedPolicyArns", role)
            if name != "Auditor":
                self.assertNotIn("DeleteObject", json.dumps(role))
                self.assertNotIn("ListBucket", json.dumps(role))

    def test_effective_roles_match_all_seven_cases(self):
        result = live.measure(DeskRecords().invoke)
        self.assertEqual((result["total"], result["matched"]), (42, 42))
        self.assertEqual((result["allowed"], result["denied"]), (30, 12))
        self.assertEqual([case["requirements_passed"] for case in result["cases"]], [4, 5, 5, 5, 6, 4, 5])
        for case in result["cases"]:
            for row in case["decisions"]:
                if row["aws"] == "deny":
                    self.assertEqual(row["writer_before"], row["writer_after"])

    def test_different_live_permission_is_reported(self):
        desk = DeskRecords()
        desk.resources["ReleaseDeskRole"]["Properties"]["Policies"] = []
        report = live.measure(desk.invoke)
        self.assertLess(report["matched"], 42)
        self.assertFalse(report["cases"][0]["decisions"][0]["match"])

    def test_unexpected_response_or_mutation_fails_and_cleans_up(self):
        for error in ("NoSuchKey", "altered", "missing", "actor"):
            desk = DeskRecords()

            def invoke(name, operation):
                result = desk.invoke(name, operation)
                if name == "ReleaseDesk":
                    if error == "NoSuchKey":
                        result["results"]["case-4/register.json"] = error
                    elif error == "altered":
                        desk.records["case-4/register.json"] = "release-operator"
                    elif error == "missing":
                        del result["results"]["case-4/register.json"]
                    else:
                        result["actor"] = "access-owner"
                return result

            stack = Mock()
            stack.invoke.side_effect = invoke
            with self.subTest(error=error), patch("verify_iam_live.progress"), self.assertRaises(ValueError):
                live.run(stack)
            stack.cleanup.assert_called_once()
