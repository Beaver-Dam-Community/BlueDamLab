import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import lab
import s3_workflow


class BatchReadbackTest(unittest.TestCase):
    def setUp(self):
        self.folder = lab.discover()["s3-002"]
        cases = json.loads((self.folder / "cases.json").read_bytes())
        self.policy = cases["Read back only the output"]["settings"]
        location = tempfile.TemporaryDirectory()
        self.addCleanup(location.cleanup)
        self.bucket = Path(location.name)
        s3_workflow.seed_objects(self.bucket, self.folder / "objects.json")

    def run_checks(self):
        return s3_workflow.exercise(self.policy, self.bucket, verify_output=True)

    def test_worker_read_matches_the_bytes_it_published(self):
        checks = self.run_checks()
        contents = (self.bucket / s3_workflow.OUTPUT).read_bytes()
        self.assertTrue(all(c.passed for c in checks))
        self.assertIn(hashlib.sha256(contents).hexdigest(), checks[3].evidence)
        self.assertIn("batch read", checks[3].evidence)
        self.assertIn("batch read was denied", checks[4].evidence)

    def test_stale_output_is_not_used_to_claim_a_successful_read(self):
        (self.bucket / s3_workflow.OUTPUT).write_bytes(s3_workflow.OUTPUT_BODY)
        checks = self.run_checks()
        self.assertEqual([c.status for c in checks], ["passed", "passed", "error", "error", "passed"])

    def test_changed_bytes_between_write_and_read_are_unavailable(self):
        publish = s3_workflow.write_output

        def changed_after_publish(bucket, rules):
            result = publish(bucket, rules)
            (bucket / s3_workflow.OUTPUT).write_bytes(b"changed since publication")
            return result

        with patch.object(s3_workflow, "write_output", changed_after_publish):
            checks = self.run_checks()
        self.assertTrue(checks[2].passed)
        self.assertEqual(checks[3].status, "error")
        self.assertIn(s3_workflow.OUTPUT, checks[3].evidence)

    def test_a_denied_write_is_a_workflow_failure_and_never_reuses_an_output(self):
        self.policy["batch"] = [{"effect": "allow", "action": "read", "folder": "output"}]
        checks = self.run_checks()
        self.assertEqual(checks[3].observed, "not published")
        self.assertEqual(checks[3].status, "failed")
        self.assertFalse((self.bucket / s3_workflow.OUTPUT).exists())

    def test_damaged_restricted_report_invalidates_both_privacy_checks(self):
        (self.bucket / s3_workflow.REPORT).unlink()
        self.assertEqual([c.status for c in self.run_checks()], ["error", "passed", "passed", "passed", "error"])
