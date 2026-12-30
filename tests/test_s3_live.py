"""Offline tests for the optional AWS rehearsal. No credentials, AWS CLI or SDK required."""

import io
import json
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timezone
from unittest.mock import patch

from aws_s3_lab import evidence, template
from aws_s3_lab.__main__ import Stack, main, run


def controls(mode):
    return {"versioning": mode, "ownership": "BucketOwnerEnforced", "encryption": "AES256",
            "public_access_block": {"BlockPublicAcls": True, "IgnorePublicAcls": True,
                                    "BlockPublicPolicy": True, "RestrictPublicBuckets": True}}


def retention_result():
    rules = template.build()["Resources"]["Retention"]["Properties"]["LifecycleConfiguration"]["Rules"]
    objects = {}
    for name in ("starter", "partial", "corrected"):
        for key in template.keys():
            expiration = None
            if key.startswith("exports/tmp/"):
                expiration = ("Tue, 05 Jan 2027", "temporary")
            elif name == "starter":
                expiration = ("Tue, 12 Jan 2027", "seasonal-cleanup")
            elif key.startswith("receipts/settled/") or (name == "corrected" and key.startswith("receipts/")):
                expiration = ("Thu, 28 Jan 2027", "receipts")
            header = None
            if expiration:
                date, rule = expiration
                prefix = "" if name == "corrected" else name + "-"
                header = f'expiry-date="{date} 00:00:00 GMT", rule-id="{prefix}{rule}"'
            objects[template.namespaced(name, key)] = {"created": "2026-12-28T02:57:07+00:00", "expiration": header}
    return {"objects": objects, "controls": controls("unversioned"),
            "rules": [{"ID": r["Id"], "Filter": {"Prefix": r["Prefix"]}, "Status": r["Status"],
                       "Expiration": {"Days": r["ExpirationInDays"]}} for r in rules]}


def recovery_result():
    return ({"controls": controls("Enabled"), "empty": True},
            {"distinct_versions": 3, "deletions": {"current": "AccessDenied", "historical": "AccessDenied"}},
            {"published": True, "stale_copy_matches": False, "approved_copy_matches": True,
             "marker_read": "NoSuchKey", "version_read_behind_marker": True, "visible_after_removal": True,
             "originals_preserved": True, "versions": 5, "markers": 0})


class S3LiveTest(unittest.TestCase):
    def test_default_only_prints_template_and_has_no_account_specific_identifiers(self):
        output = io.StringIO()
        with patch("sys.argv", ["aws_s3_lab"]), patch("subprocess.run") as command, redirect_stdout(output):
            self.assertEqual(main(), 0)
        command.assert_not_called()
        self.assertEqual(json.loads(output.getvalue()), template.build())
        self.assertNotIn("arn:aws:iam::", output.getvalue())

    def test_iam_scope_and_storage_controls(self):
        resources = template.build()["Resources"]
        self.assertEqual(len(resources), 8)
        for name in ("Publisher", "Restorer", "Inspector"):
            role = resources[name + "Role"]["Properties"]
            principal = role["AssumeRolePolicyDocument"]["Statement"][0]["Principal"]
            self.assertEqual(principal, {"Service": "lambda.amazonaws.com"})
            self.assertNotIn("ManagedPolicyArns", role)
            self.assertNotIn("*", json.dumps(role))
            policy = role["Policies"][0]["PolicyDocument"]["Statement"]
            if name == "Publisher":
                self.assertEqual(policy, [template.grant("Recovery", ["s3:PutObject"], ["catalog/current.csv"])])
            elif name == "Inspector":
                self.assertEqual(len(policy[1]["Resource"]), 18)
                self.assertNotIn("Recovery", json.dumps(policy))
            else:
                self.assertNotIn("Retention", json.dumps(policy))
            function = resources[name]["Properties"]
            self.assertEqual(function["Role"]["Fn::GetAtt"], [name + "Role", "Arn"])
            compile(function["Code"]["ZipFile"], "index.py", "exec")
        for name in ("Recovery", "Retention"):
            props = resources[name]["Properties"]
            self.assertNotIn("BucketName", props)
            self.assertEqual(props["PublicAccessBlockConfiguration"], controls("Enabled")["public_access_block"])

    def test_unexpected_lifecycle_or_unprotected_object_fails(self):
        sample = retention_result()
        result = evidence.retention(sample)
        self.assertEqual(result["headers_checked"], 18)
        self.assertFalse(result["physical_expiration_observed"])
        sample["objects"]["receipts/pending/april-24.json"]["expiration"] = None
        with self.assertRaisesRegex(ValueError, "receipts/pending"):
            evidence.retention(sample)
        sample = retention_result()
        sample["rules"][0]["Expiration"]["Days"] = 8
        with self.assertRaisesRegex(ValueError, "lifecycle"):
            evidence.retention(sample)
        sample = retention_result()
        sample["objects"]["evidence/ticket-17.json"]["expiration"] = sample["objects"]["exports/tmp/pack-17.csv"]["expiration"]
        with self.assertRaisesRegex(ValueError, "evidence"):
            evidence.retention(sample)

    def test_deadline_is_based_on_utc_not_local_date(self):
        self.assertEqual(evidence.deadline("2026-12-29T08:59:59+09:00", 7),
                         datetime(2027, 1, 5, tzinfo=timezone.utc))
        with self.assertRaises(ValueError):
            evidence.deadline("2026-12-29T08:59:59", 7)

    def test_restoration_needs_readback_denials_and_full_history(self):
        before, publication, restored = recovery_result()
        self.assertEqual(evidence.recovery(before, publication, restored)["checks_passed"], 5)
        for field, value in restored.items():
            wrong = not value if type(value) is bool else "unexpected"
            with self.subTest(field=field), self.assertRaises(ValueError):
                evidence.recovery(before, publication, {**restored, field: wrong})
        for deletion in ("current", "historical"):
            wrong = {**publication, "deletions": {**publication["deletions"], deletion: "NotFound"}}
            with self.assertRaises(ValueError):
                evidence.recovery(before, wrong, restored)

    def test_failed_measurement_still_runs_cleanup(self):
        stack = Stack("training", "ap-northeast-2")
        with patch.object(stack, "create"), patch.object(stack, "cleanup") as cleanup, patch(
                "aws_s3_lab.__main__.progress"), patch.object(stack, "invoke", side_effect=RuntimeError("No data")):
            with self.assertRaisesRegex(RuntimeError, "No data"):
                run(stack)
        cleanup.assert_called_once()

    def test_cleanup_stops_before_deleting_stack_if_contents_are_unknown(self):
        stack = Stack("training", "ap-northeast-2")
        with patch.object(stack, "invoke", side_effect=[{"empty": False}, {"empty": True}]) as invoke, patch.object(
                stack, "cfn") as cfn:
            with self.assertRaisesRegex(RuntimeError, "Stack kept"):
                stack.cleanup()
        self.assertEqual(invoke.call_count, 2)
        cfn.assert_not_called()
