"""Optional AWS SDK contract exercise using an in-memory Moto account."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from incident import recovery_aws as aws
from incident.recovery import Recovery, KEY

try:
    from moto import mock_aws
except ImportError:
    mock_aws = None


@unittest.skipUnless(mock_aws, "Install moto[s3,iam,sts] to exercise the S3 transport.")
class RecoveryTransport(unittest.TestCase):
    def test_full_cycle(self):
        import boto3
        from botocore.client import BaseClient

        # Moto omits the four default public access blocks on newly created buckets.
        original = BaseClient._make_api_call

        def create_private(client, operation, params):
            result = original(client, operation, params)
            if operation == "CreateBucket":
                client.put_public_access_block(Bucket=params["Bucket"], PublicAccessBlockConfiguration={
                    "BlockPublicAcls": True, "BlockPublicPolicy": True,
                    "IgnorePublicAcls": True, "RestrictPublicBuckets": True})
            return result

        with mock_aws(), tempfile.TemporaryDirectory() as tmp:
            region = "ap-northeast-2"
            session = boto3.Session(region_name=region)
            iam = session.client("iam")
            for role in (aws.OPERATOR, aws.READER):
                iam.create_role(RoleName=role, AssumeRolePolicyDocument=json.dumps({
                    "Version": "2012-10-17", "Statement": []}))
            creds = session.client("sts").assume_role(RoleArn="arn:aws:iam::123456789012:role/" + aws.OPERATOR,
                                                       RoleSessionName="test")["Credentials"]
            op = boto3.Session(region_name=region, aws_access_key_id=creds["AccessKeyId"],
                               aws_secret_access_key=creds["SecretAccessKey"],
                               aws_session_token=creds["SessionToken"])
            store = Recovery(Path(tmp), ("training", region))

            def run(action, value="confirm"):
                data = store.view()
                return store.action(dict(action=action, value=value, attempt=data["attempt"],
                                         revision=data["revision"]))

            with patch("boto3.Session", return_value=op), patch.object(BaseClient, "_make_api_call", create_private):
                checked = run("preflight", "")
                self.assertEqual(checked["verifiedAccount"], "123456789012")
                self.assertNotIn("verifiedAccount", store.view())
                with self.assertRaises(ValueError):
                    run("deploy", "confirm:000000000000")
                self.assertEqual(op.client("s3").list_buckets()["Buckets"], [])
                created = run("deploy", "confirm:" + checked["verifiedAccount"])
                self.assertEqual(created["env"]["phase"], "warming")
                self.assertEqual(created["env"]["account"], checked["verifiedAccount"])
                self.assertEqual(run("preflight", "")["verifiedAccount"], created["env"]["account"])
                self.assertEqual(store.view(), created)
                self.assertTrue(all(not v["version"] for v in created["versions"]))
                with self.assertRaises(ValueError):
                    run("seed")
                with patch("incident.recovery.time.time", return_value=created["env"]["readyAt"] + 1):
                    ready = run("seed")
                self.assertEqual(ready["env"]["phase"], "ready")
                bucket = ready["env"]["bucket"]
                event = next(e for e in ready["events"] if e[3] == KEY and e[1][:5] > ready["signed"])
                approved, = [v for v in ready["versions"] if v["content"] == ready["receipt"]]
                run("cite", event[0])
                run("choose", approved["ref"])
                grade = run("grade", "")
                self.assertEqual(grade["report"]["score"], 50)
                self.assertEqual(len(grade["report"]["inventory"]["timeline"]), 3)
                s3 = op.client("s3")
                source = approved["version"]
                s3.copy_object(Bucket=bucket, Key=KEY, CopySource=dict(Bucket=bucket, Key=KEY, VersionId=source))
                before = store.view()
                self.assertEqual(run("preflight", "")["verifiedAccount"], ready["env"]["account"])
                self.assertEqual(store.view(), before)
                with patch.object(aws.Storage, "reader_credentials", side_effect=AssertionError):
                    preview = run("refresh", "")
                self.assertEqual(store.view(), before)
                inventory = preview.pop("observation")
                self.assertEqual(preview, before)
                self.assertEqual(inventory["intact"], [v["ref"] for v in ready["versions"]])
                self.assertTrue(inventory["statusIntact"])
                self.assertEqual(len(inventory["timeline"]), 4)
                latest, = [v for v in inventory["timeline"] if v["id"] == inventory["current"]]
                self.assertIsNone(latest["original"])
                self.assertEqual(latest["matches"], approved["ref"])
                self.assertTrue(latest["modified"])
                graded = run("grade", "")
                self.assertEqual(graded["report"]["score"], 100)
                before, after = graded["history"]
                self.assertEqual({name: points - before["points"][name]
                                  for name, points in after["points"].items() if points != before["points"][name]},
                                 {"Approved contents": 30, "New current version": 10, "Dispatch reader": 10})
                end = run("end")["env"]
                self.assertEqual(end["phase"], "deleted")
                self.assertEqual(end["cleanup"], {"versions": 5, "markers": 0})
                self.assertEqual(end["bucket"], bucket)
                self.assertTrue(end["ended"])
                self.assertEqual(store.view()["env"], end)
                self.assertEqual(s3.list_buckets()["Buckets"], [])
                with self.assertRaises(ValueError):
                    run("refresh", "")
                with self.assertRaises(ValueError):
                    run("preflight", "")
                self.assertEqual(store.view()["report"]["score"], 100)
