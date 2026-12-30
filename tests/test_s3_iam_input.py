import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

import lab


BUCKET = "arn:aws:s3:::cloud-defense-lab-example"


def document(*statements):
    return {"Version": "2012-10-17", "Statement": list(statements)}


class S3IAMInputTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / "edited IAM policies.json"

    def grade(self, policies, scenario="s3-001", *, bucket_arn=None):
        self.path.write_text(json.dumps(policies), encoding="utf-8")
        output = io.StringIO()
        with redirect_stdout(output):
            scope = [] if bucket_arn is None else ["--bucket-arn", bucket_arn]
            code = lab.main(["grade", scenario, "--iam-policies", str(self.path), "--compare", "--json", *scope],
                            workspace=self.path.parent / "unused")
        self.assertFalse((self.path.parent / "unused").exists())
        return code, json.loads(output.getvalue())

    def test_arrays_preserve_the_original_statement_numbers(self):
        broad = {"Sid": "Office", "Effect": "Allow", "Action": ["S3:GETOBJECT", "s3:PutObject"],
                 "Resource": [f"{BUCKET}/*", f"{BUCKET}/restricted/*"]}
        deny = {"Effect": "Deny", "Action": "s3:GetObject", "Resource": f"{BUCKET}/restricted/*"}
        batch = {"Effect": "Allow", "Action": "s3:PutObject", "Resource": f"{BUCKET}/output/*"}
        for staff in ([broad, deny], [deny, broad]):
            policies = {"staff": document(*staff), "batch": {"Version": "2012-10-17", "Statement": batch}}
            code, report = self.grade(policies)
            self.assertEqual(code, 0)
            self.assertEqual(report["summary"]["passed"], 3)
            evidence = report["checks"][0]["evidence"]
            for number, statement in enumerate(staff, 1):
                self.assertEqual(evidence.count(f"#{number} {statement['Effect'].lower()}"), 1)
            self.assertEqual(report["checks"][0]["starter"]["status"], "failed")

    def test_omitted_roles_have_no_access(self):
        code, report = self.grade({})
        self.assertEqual(code, 1)
        self.assertEqual([row["observed"] for row in report["checks"]], ["deny", "deny", "deny"])

    def test_explicit_bucket_scopes_every_role_and_is_recorded(self):
        bucket = "arn:aws:s3:::cdl-mock-reports"
        staff = {"Effect": "Allow", "Action": "s3:GetObject", "Resource": f"{bucket}/notices/*"}
        batch = {"Effect": "Allow", "Action": "s3:PutObject", "Resource": f"{bucket}/output/*"}
        policies = {"staff": document(staff), "batch": document(batch)}
        code, report = self.grade(policies, bucket_arn=bucket)
        self.assertEqual(code, 0)
        self.assertEqual(report["bucket_arn"], bucket)
        self.assertEqual(self.grade(policies)[0], 2)
        for invalid in ("*", "arn:aws:s3:::cdl-*", f"{bucket}/notices", "cdl-mock-reports"):
            with self.subTest(bucket=invalid):
                self.assertEqual(self.grade({}, bucket_arn=invalid)[0], 2)
        policies["batch"] = document(dict(batch, Resource=f"{BUCKET}/output/*"))
        self.assertEqual(self.grade(policies, bucket_arn=bucket)[0], 2)
        with self.assertRaisesRegex(ValueError, "requires --iam-policies"):
            lab.evaluate(lab.discover()["s3-001"], self.path, bucket_arn=bucket)

    def test_unsupported_syntax_never_becomes_a_passing_denial(self):
        allow = {"Effect": "Allow", "Action": "s3:GetObject", "Resource": f"{BUCKET}/notices/*"}
        policies = [
            {"staff": document(dict(allow, Condition={}))},
            {"staff": document(dict(allow, Action="s3:*"))},
            {"staff": document(dict(allow, Resource="arn:aws:s3:::different/*"))},
            {"staff": document(dict(allow, Action=[]))},
            {"staff": document(dict(allow, Effect="allow"))},
            {"staff": document(dict(allow, Sid="Repeated"), dict(allow, Sid="Repeated"))},
            {"staff": document()},
            {"staff": {"Version": "2008-10-17", "Statement": allow}},
            {"unrecognized-role": document(allow)},
        ]
        for policy in policies:
            with self.subTest(policy=policy):
                code, report = self.grade(policy)
                self.assertEqual((code, report["status"]), (2, "error"))
                self.assertNotIn("checks", report)
        self.assertEqual(self.grade({}, "share-001")[0], 2)

    def test_saved_policy_comparison_uses_the_same_fixture_bucket_for_both_inputs(self):
        bucket = "arn:aws:s3:::cdl-policy-review"
        allow = {"Effect": "Allow", "Action": "s3:GetObject", "Resource": f"{bucket}/*"}
        old = self.path.parent / "previous-policies.json"
        old.write_text(json.dumps({"staff": document(allow)}), encoding="utf-8")
        self.path.write_text(json.dumps({"staff": document(dict(allow, Resource=f"{bucket}/notices/*"))}),
                             encoding="utf-8")
        out = io.StringIO()
        with redirect_stdout(out):
            code = lab.main(["grade", "s3-001", "--iam-policies", str(self.path), "--compare-to", str(old),
                             "--bucket-arn", bucket, "--json"], workspace=self.path.parent / "unused")
        self.assertEqual(code, 1)
        report = json.loads(out.getvalue())
        self.assertEqual(report["checks"][0]["saved"]["observed"], "allow")
        self.assertEqual(report["checks"][0]["observed"], "deny")
        self.assertEqual(report["bucket_arn"], bucket)
