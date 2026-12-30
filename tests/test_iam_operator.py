"""IAM-001 operator and protected workload permissions. No AWS access needed."""

import json
import unittest
from fnmatch import fnmatchcase
from unittest.mock import Mock

from aws_s3_lab.stack import Stack
import iam_operator as op
from incident.console_iam import inventory, template
from verify_iam_live import build

ACCOUNT = "000000000000"
REGION = "ap-northeast-2"
PREFIX = "arn:aws:iam::" + ACCOUNT + ":"
SESSION = f"arn:aws:sts::{ACCOUNT}:assumed-role/{op.OPERATOR}/test"


class OperatorTests(unittest.TestCase):
    def test_one_named_principal_and_no_long_lived_keys(self):
        resources = op.bootstrap(ACCOUNT, REGION, op.LOGIN)["Resources"]
        self.assertEqual(len(resources), 3)
        role = resources["Operator"]["Properties"]
        self.assertEqual(role["MaxSessionDuration"], 3600)
        trust = role["AssumeRolePolicyDocument"]["Statement"]
        self.assertEqual(trust, [{"Effect": "Allow", "Action": "sts:AssumeRole",
                                  "Principal": {"AWS": PREFIX + "user/" + op.LOGIN}}])
        self.assertNotIn("AWS::IAM::AccessKey", json.dumps(resources))
        for bad in ["*", "", "different/path", "root:*"]:
            with self.assertRaises(ValueError):
                op.bootstrap(ACCOUNT, REGION, bad)

    def test_root_and_incorrect_dedicated_profile_fail_closed(self):
        stack = Stack("cdl-iam001", REGION)
        for value in ("", PREFIX + "root", PREFIX + "user/" + op.LOGIN, SESSION.replace(op.OPERATOR, "other")):
            with self.assertRaises(ValueError):
                op.configure(stack, {"Account": ACCOUNT, "Arn": value})
        with self.assertRaises(ValueError):
            op.configure(Stack("other", REGION), {"Account": ACCOUNT, "Arn": PREFIX + "root"})

    def test_operator_cannot_write_its_own_role_or_workload_boundaries(self):
        rows = op.permissions(ACCOUNT, REGION)["Statement"]
        for row in rows:
            self.assertNotIn("*", row["Resource"])
            self.assertNotIn("*", "".join(row["Action"]))
            self.assertTrue(set(row["Action"]).isdisjoint({
                "iam:CreateAccessKey", "iam:UpdateAssumeRolePolicy", "iam:DeleteRolePermissionsBoundary",
                "s3:PutObject", "s3:GetObject", "s3:DeleteObject"}))
            if "iam:CreateRole" in row["Action"]:
                self.assertIn("iam:PermissionsBoundary", row["Condition"]["ArnEquals"])
            if "iam:PassRole" in row["Action"]:
                self.assertEqual(row["Condition"]["StringEquals"]["iam:PassedToService"], "lambda.amazonaws.com")
            for target in ["role/" + op.OPERATOR, "policy/" + op.DESK, "policy/" + op.AUDIT]:
                if any(fnmatchcase(PREFIX + target, pattern) for pattern in row["Resource"]):
                    self.assertTrue(all(a.startswith(("iam:Get", "iam:List")) for a in row["Action"]))

    def test_console_and_short_lived_stacks_receive_boundaries(self):
        for kind, builder in (("iam-console", template), ("iam", build)):
            stack = Stack("cdl-iam001", REGION, kind=kind, build=builder)
            op.configure(stack, {"Account": ACCOUNT, "Arn": SESSION})
            resources = stack.build()["Resources"]
            self.assertNotIn("ExerciseBoundary", resources)
            for role in ("AccessDeskRole", "ReleaseDeskRole", "AuditorRole"):
                name = op.AUDIT if role == "AuditorRole" else op.DESK
                self.assertEqual(resources[role]["Properties"]["PermissionsBoundary"], PREFIX + "policy/" + name)
            if kind == "iam-console":
                entries = [{"LogicalResourceId": k, "ResourceType": r["Type"],
                            "PhysicalResourceId": (PREFIX + "policy/" if r["Type"] == "AWS::IAM::ManagedPolicy"
                                                   else "") + stack.name + "-" + k}
                           for k, r in resources.items()]
                stack.cfn = Mock(return_value={"StackResourceSummaries": entries})
                self.assertEqual(inventory(stack, ACCOUNT)["ExerciseBoundary"], PREFIX + "policy/" + op.DESK)
                self.assertEqual(len(entries), 10)

    def test_desk_boundary_is_account_and_object_specific(self):
        desk = op.boundary(ACCOUNT)["Statement"]
        for row in desk:
            self.assertEqual(row["Condition"]["StringEquals"]["s3:ResourceAccount"], ACCOUNT)
            self.assertNotIn("s3:DeleteObject", row["Action"])
            for resource in row["Resource"]:
                self.assertIn("-records-*/case-?/", resource)
                self.assertEqual(resource.endswith("/status.json"), row["Action"] == ["s3:GetObject"])
