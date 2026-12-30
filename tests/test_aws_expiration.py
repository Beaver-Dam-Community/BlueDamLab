"""Offline checks for the separate S3 Lifecycle event rehearsal."""

import io
import json
import unittest
from contextlib import redirect_stdout
from unittest.mock import Mock, patch

import verify_expiration_aws as runner
from aws_s3_lab.expiration import DATE, PREFIXES, build, evaluate, samples


def receipt(action, key, timestamp):
    return {"event": action, "time": timestamp, "key": key}


def observation(complete):
    rows = {}
    for key in samples():
        current = {"created": "2026-12-28T03:26:26+00:00", "expiration": None}
        expired = None
        if key.startswith(PREFIXES):
            if complete:
                current = None
                expired = receipt("LifecycleExpiration:Delete", key, "2026-12-29T06:37:42Z")
            else:
                rule = "receipts" if "/receipts/" in key else "temporary"
                current["expiration"] = f'expiry-date="Wed, 01 Jan 2025 00:00:00 GMT", rule-id="{rule}"'
        rows[key] = {"current": current, "expired": expired,
                     "put": receipt("ObjectCreated:Put", key, "2026-12-28T03:26:25.650Z")}
    return {"objects": rows, "schedule": dict.fromkeys(PREFIXES, DATE)}


class LifecycleTest(unittest.TestCase):
    def test_template_is_offline_and_receipts_cannot_trigger_notifications(self):
        output = io.StringIO()
        with patch("sys.argv", ["verify_expiration_aws"]), patch("subprocess.run") as cmd, redirect_stdout(output):
            self.assertEqual(runner.main(), 0)
        cmd.assert_not_called()
        resources = json.loads(output.getvalue())["Resources"]
        self.assertEqual(resources, build()["Resources"])
        bucket = resources["Samples"]["Properties"]
        self.assertNotIn("VersioningConfiguration", bucket)
        self.assertEqual({r["Prefix"] for r in bucket["LifecycleConfiguration"]["Rules"]}, set(PREFIXES))
        rules = bucket["NotificationConfiguration"]["LambdaConfigurations"]
        self.assertEqual({r["Event"] for r in rules}, {"s3:LifecycleExpiration:Delete", "s3:ObjectCreated:Put"})
        for r in rules:
            self.assertEqual(r["Filter"]["S3Key"]["Rules"], [{"Name": "prefix", "Value": "trial/"}])
        grants = resources["CaptureRole"]["Properties"]["Policies"][0]["PolicyDocument"]["Statement"]
        self.assertEqual(len(grants), 1)
        self.assertEqual(grants[0]["Action"], ["s3:PutObject"])
        for obj in grants[0]["Resource"]:
            self.assertTrue(obj["Fn::Join"][1][-1].startswith("proof/"))
        self.assertNotIn("*", json.dumps(resources["ObserverRole"]))

    def test_both_expiration_event_and_absence_are_required(self):
        data = observation(False)
        key = "trial/exports/tmp/pack-17.csv"
        self.assertEqual(len(evaluate(data)["pending"]), 3)
        row = data["objects"][key]
        row["expired"] = observation(True)["objects"][key]["expired"]
        self.assertIn(key, evaluate(data)["pending"])
        row["current"] = None
        self.assertEqual(evaluate(data)["confirmed"], [key])
        row["expired"] = None
        self.assertIn(key, evaluate(data)["pending"])
        done = evaluate(observation(True))
        self.assertEqual((done["status"], len(done["confirmed"]), len(done["protected"])), ("passed", 3, 3))

    def test_missing_creation_and_untrusted_deletion_outcomes(self):
        key = "trial/receipts/pending/april-24.json"
        data = observation(True)
        data["objects"][key]["put"] = None
        self.assertEqual(evaluate(data)["pending"], [key])
        for field, value in (("event", "ObjectRemoved:Delete"), ("key", "unrelated"),
                             ("time", "2024-01-01T00:00:00Z")):
            data = observation(True)
            data["objects"][key]["expired"][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                evaluate(data)

    def test_control_loss_or_wrong_expiration_stops_the_test(self):
        data = observation(True)
        data["objects"]["trial/evidence/ticket-17.json"]["current"] = None
        with self.assertRaisesRegex(ValueError, "Protected"):
            evaluate(data)
        data = observation(False)
        data["objects"]["trial/exports/tmp/pack-17.csv"]["current"]["expiration"] = None
        with self.assertRaisesRegex(ValueError, "Unexpected expiration"):
            evaluate(data)

    def test_expired_session_preserves_the_existing_run_and_redacts_cli_details(self):
        stack = runner.Stack("training", "ap-northeast-2", build=build, kind="expiry", cleaners=("Observer",))
        error = b"Your session has expired. Please reauthenticate using 'aws login'. Private details."
        with patch("subprocess.run", return_value=Mock(returncode=1, stderr=error)) as cli:
            with self.assertRaisesRegex(RuntimeError, "aws login --profile") as exc:
                runner.resume(stack, "cdl-expiry-live-123456789abc")
        self.assertNotIn("Private details", str(exc.exception))
        cli.assert_called_once()
        self.assertEqual(cli.call_args.args[0][1:3], ["cloudformation", "describe-stacks"])

    def test_wrong_stack_and_changed_template_are_rejected(self):
        stack = Mock()
        with self.assertRaises(ValueError):
            runner.resume(stack, "existing-project")
        stack.request.assert_not_called()
        name = "cdl-expiry-live-123456789abc"
        stack.request.return_value = {"Stacks": [{"StackName": name, "StackId": "fixture",
            "StackStatus": "CREATE_COMPLETE", "Tags": [{"Key": "Project", "Value": "CloudDefenseLab"},
                {"Key": "Purpose", "Value": "TemporaryEXPIRYTest"}]}]}
        stack.cfn.return_value = {"TemplateBody": {"Resources": {}}}
        with self.assertRaisesRegex(ValueError, "template differs"):
            runner.resume(stack, name)
        stack.invoke.assert_not_called()
        stack.cleanup.assert_not_called()
