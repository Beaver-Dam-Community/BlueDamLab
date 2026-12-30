"""Console practice tests. No credentials or AWS requests are required."""

import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import lab
from incident import console_iam as ci
from incident.console import ConsoleWorkspace, operation_lock
from incident.store import Conflict, Workspace
from test_incident import resolved


class TransportTests(unittest.TestCase):
    def test_fail_closed_and_fallback(self):
        from incident.fast_aws import GradingStack, for_grade
        stack = object.__new__(GradingStack)
        with patch("incident.fast_aws.find_spec", return_value=None):
            self.assertIs(for_grade(stack), stack)
        stack.clients = {"iam": Mock(), "lambda": Mock()}
        stack.clients["iam"].list_role_policies.return_value = {"IsTruncated": True}
        with self.assertRaises(ValueError):
            stack.request("iam", "list-role-policies", "--role-name", "desk")
        with self.assertRaises(ValueError):
            stack.request("iam", "delete-role")
        stack.name = "training"
        stack.functions = {"Auditor": "training-audit"}
        with self.assertRaises(ValueError):
            stack.invoke("Auditor", "exercise")
        stream = Mock()
        stack.clients["lambda"].invoke.return_value = {"StatusCode": 200, "Payload": stream,
                                                       "FunctionError": "Unhandled"}
        with self.assertRaises(RuntimeError):
            stack.invoke("Auditor", "inspect")
        stream.close.assert_called_once()
        stream.read.assert_not_called()


class PolicyTests(unittest.TestCase):
    def test_template_uses_same_grants_and_caps_both_roles(self):
        resources = ci.template()["Resources"]
        self.assertEqual(len(resources), 11)
        original = ci.iam.case_file()["original"]
        for name, role in ci.DESKS.items():
            props = resources[role + "Role"]["Properties"]
            self.assertNotIn("Policies", props)
            self.assertEqual(props["PermissionsBoundary"], {"Ref": ci.BOUNDARY})
            self.assertEqual(props["ManagedPolicyArns"], [{"Ref": ci.POLICIES[k]}
                                                         for k in original["assignments"][name]])
        for logical in [*ci.POLICIES.values(), ci.BOUNDARY]:
            self.assertNotIn("*", json.dumps(resources[logical]))

    def test_only_exact_object_action_pairs_are_accepted(self):
        def parse(**override):
            stmt = dict(Effect="Allow", Action="s3:PutObject", Resource="arn:aws:s3:::training/case-0/register.json")
            stmt.update(override)
            return ci.parse_policy({"Version": "2012-10-17", "Statement": stmt}, "training", "example")
        self.assertEqual(parse(), ["update-access"])
        keys = ["arn:aws:s3:::training/case-0/" + key for key in ("register.json", "release.json")]
        self.assertCountEqual(parse(Resource=keys, Action=["s3:PutObject"]), ["publish-release", "update-access"])
        for invalid in ({"Action": "s3:*"}, {"Effect": "Deny"}, {"Condition": {}},
                        {"Resource": "*"}, {"Resource": "arn:aws:s3:::other/case-0/register.json"},
                        {"Action": ["s3:GetObject", "s3:PutObject"]}, {"NotResource": "*"}):
            with self.subTest(invalid=invalid), self.assertRaises(ci.InvalidLab):
                parse(**invalid)

    def test_only_known_attachments_and_the_expected_boundary_are_supported(self):
        ids = {logical: logical for logical in ci.template()["Resources"]}
        ids["Records"] = "lab"
        raw = ci.template()["Resources"]
        docs = {}
        for logical in [*ci.POLICIES.values(), ci.BOUNDARY]:
            policy = raw[logical]["Properties"]["PolicyDocument"]
            for statement in policy["Statement"]:
                key = statement["Resource"][0]["Fn::Join"][1][-1]
                statement["Resource"] = "arn:aws:s3:::lab/" + key
            docs[logical] = policy
        inline = []
        attached = []
        boundary = [ci.BOUNDARY]

        def request(service, op, flag, resource, *args):
            self.assertEqual(service, "iam")
            if op == "get-policy":
                return {"Policy": {"DefaultVersionId": "v1"}}
            if op == "get-policy-version":
                return {"PolicyVersion": {"Document": docs[resource], "IsDefaultVersion": True}}
            props = raw[resource]["Properties"]
            if op == "get-role":
                return {"Role": {"PermissionsBoundary": {"PermissionsBoundaryArn": boundary[0]},
                                 "AssumeRolePolicyDocument": props["AssumeRolePolicyDocument"]}}
            if op == "list-role-policies":
                return {"PolicyNames": inline}
            if op == "list-attached-role-policies":
                return {"AttachedPolicies": attached + [{"PolicyArn": v["Ref"]} for v in props["ManagedPolicyArns"]]}
            raise AssertionError(op)

        stack = Mock()
        stack.request.side_effect = request
        result = ci.read_settings(stack, ids)
        self.assertEqual(result["policies"], ci.iam.case_file()["original"]["policies"])
        inline.append("unexpected")
        with self.assertRaises(ci.InvalidLab):
            ci.read_settings(stack, ids)
        inline.clear()
        attached.append({"PolicyArn": "other"})
        with self.assertRaises(ci.InvalidLab):
            ci.read_settings(stack, ids)
        attached.clear()
        boundary[0] = "other"
        with self.assertRaises(ci.InvalidLab):
            ci.read_settings(stack, ids)

    @patch("incident.console_iam.measure")
    @patch("incident.console_iam.read_settings")
    def test_grade_reads_aws_and_rejects_concurrent_changes(self, read, measure):
        case = ci.iam.case_file()
        draft = resolved(case)
        submitted = draft["policy"]
        draft["policy"] = case["original"]
        stack = Mock()
        stack.invoke.return_value = {"empty": True}
        checks = ci.iam.grade(case, dict(draft, policy=submitted))["checks"]
        rows = [dict(role=c["role"], duty=c["duty"], key="key", operation="operation",
                     response="OK" if c["passed"] and c["observed"] == "allow" else "AccessDenied",
                     writer_before="seed", writer_after="seed") for c in checks]
        measure.return_value = {"matched": 6, "cases": [{"decisions": rows}]}
        read.return_value = submitted
        snapshot, report = ci.inspect(stack, {}, case, draft)
        self.assertEqual(snapshot["policy"], submitted)
        self.assertEqual(report["score"], 100)
        self.assertEqual(sum(c["s3"]["response"] == "AccessDenied" for c in report["checks"]), 2)
        read.side_effect = [submitted, case["original"]]
        with self.assertRaises(ci.InvalidLab):
            ci.inspect(stack, {}, case, draft)
        measure.return_value["matched"] = 5
        read.side_effect = [submitted]
        with self.assertRaises(ci.InvalidLab):
            ci.inspect(stack, {}, case, draft)


class ConsoleLifecycle(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.aws = ("training", "ap-northeast-2")
        self.store = ConsoleWorkspace(self.root, self.aws)
        self.env = {"phase": "ready", "stack": "cdl-test", "region": self.aws[1],
                    "arn": "arn:aws:cloudformation:ap-northeast-2:000000000000:stack/cdl-test/id",
                    "account": "000000000000"}
        self.params = {"action": "grade", "attempt": 1, "revision": 0, "confirm": True}

    def test_console_mode_is_separate_and_opt_in(self):
        with patch("incident.server.serve", return_value=0) as serve:
            lab.main(["web", "--aws-console", "--aws-profile", self.aws[0], "--region", self.aws[1]],
                     workspace=self.root)
            serve.assert_called_once_with(self.root, 0, aws=self.aws, console=True)
        self.assertNotEqual(self.store.db, Workspace(self.root).db)
        self.assertEqual(self.store.state()["console"]["phase"], "idle")
        with self.assertRaises(Conflict):
            self.store.start(self.params)
        for change in (dict(confirm=False), dict(stack="other"), dict(profile="other"), dict(revision=True)):
            with self.assertRaises(ValueError):
                self.store.start(dict(self.params, **change))

    def test_cannot_set_policy_from_browser_or_restart_over_active_lab(self):
        self.store._checkpoint(self.env)
        state = self.store.state()
        self.assertNotIn("arn", state["console"])
        self.assertNotIn("account", state["console"])
        with self.assertRaises(Conflict):
            self.store.update("restart", state)
        with self.assertRaises(ValueError):
            self.store.update("validate", state)
        state["draft"]["policy"]["assignments"]["release-operator"] = []
        with self.assertRaises(ValueError):
            self.store.update("save", state)
        with self.assertRaises(ValueError):
            ConsoleWorkspace(self.root, ("training", "us-east-1"))

    @patch("incident.console.inventory")
    @patch("incident.console.for_grade", new=lambda stack: stack)
    @patch("incident.console.Stack")
    def test_desk_links_only_read_the_two_verified_roles(self, factory, inventory):
        stack = factory.return_value
        lookup = {"stack": self.env["stack"]}
        with self.assertRaises(Conflict):
            self.store.desk_links(lookup)
        keys = ci.aliases(self.store.case)
        roles = {role: key + "Role" for role, key in ci.DESKS.items()}
        policies = {name: key for name, key in keys.items()}
        self.store._checkpoint(dict(self.env, roles=roles, policies=policies))
        with self.assertRaises(Conflict):
            self.store.desk_links(dict(lookup, role="other"))
        prefix = "arn:aws:iam::000000000000:policy/"
        inventory.return_value = {**{v: v for v in roles.values()}, **{k: prefix + k for k in keys.values()}}
        tags = [{"Key": "Project", "Value": "CloudDefenseLab"},
                {"Key": "Purpose", "Value": "TemporaryIAM-CONSOLETest"}]
        stack.cfn.return_value = {"Stacks": [{"StackName": self.env["stack"], "StackId": self.env["arn"],
                                              "StackStatus": "CREATE_COMPLETE", "Tags": tags}]}
        identity = {"Account": self.env["account"], "Arn": "arn:aws:sts::000000000000:assumed-role/training/lab"}
        name = next(iter(keys))
        grant = {"AttachedPolicies": [{"PolicyArn": prefix + keys[name]}]}
        before = self.store.state()
        stack.request.side_effect = [identity, grant, {"AttachedPolicies": []}]
        links = self.store.desk_links(lookup)
        self.assertEqual(list(links["assignments"].values()), [[name], []])
        self.assertEqual([c.args[1] for c in stack.request.call_args_list],
                         ["get-caller-identity", "list-attached-role-policies", "list-attached-role-policies"])
        for value in (dict(grant, IsTruncated=True), {"AttachedPolicies": [{"PolicyArn": "other"}]},
                      {}, RuntimeError("private message")):
            stack.request.side_effect = [identity, value]
            with self.assertRaises(ValueError) as error:
                self.store.desk_links(lookup)
            self.assertNotIn("private message", str(error.exception))
        stack.request.side_effect = [dict(identity, Account="111111111111")]
        with self.assertRaisesRegex(ValueError, "training account"):
            self.store.desk_links(lookup)
        self.assertEqual(self.store.state(), before)
        stack.invoke.assert_not_called()

    def test_interrupted_operation_recovery(self):
        with operation_lock(self.store.operation):
            self.store._checkpoint(dict(self.env, phase="grading"))
            self.assertEqual(ConsoleWorkspace(self.root, self.aws).state()["console"]["phase"], "grading")
            with self.assertRaises(Conflict):
                self.store.start(self.params)
        recovered = ConsoleWorkspace(self.root, self.aws)
        self.assertEqual(recovered.state()["console"]["phase"], "ready")
        self.store._checkpoint(dict(self.env, phase="deleting"))
        recovered = ConsoleWorkspace(self.root, self.aws)
        self.assertEqual(recovered.state()["console"]["phase"], "attention")
        with self.assertRaises(ValueError):
            recovered.acknowledge_cleanup("other")
        recovered.acknowledge_cleanup(self.env["stack"])
        self.assertEqual(recovered.state()["console"]["phase"], "deleted")
        self.assertEqual(recovered.update("restart", recovered.state())["console"]["phase"], "idle")

    @patch("incident.console.for_grade", new=lambda stack: stack)
    @patch("incident.console.progress")
    @patch("incident.console.Stack")
    def test_wrong_account_never_reaches_stack_or_lambda(self, factory, progress):
        self.store._checkpoint(self.env)
        stack = factory.return_value
        stack.request.return_value = {"Account": "111111111111",
                                      "Arn": "arn:aws:sts::111111111111:assumed-role/training/test"}
        done = threading.Event()
        progress.side_effect = lambda msg: done.set() if msg.endswith("ready.") else None
        self.store.start(self.params)
        self.assertTrue(done.wait(5))
        stack.cfn.assert_not_called()
        stack.invoke.assert_not_called()
        self.assertIn("account", self.store.state()["console"]["message"])
        self.assertIsNone(self.store.state()["report"])
        for _ in range(100):
            try:
                with operation_lock(self.store.operation):
                    break
            except Conflict:
                time.sleep(0.01)
