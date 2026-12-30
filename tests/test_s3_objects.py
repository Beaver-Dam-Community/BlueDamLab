import io
import json
import runpy
import shutil
import tempfile
import unittest
from pathlib import Path
from contextlib import redirect_stdout

import lab


class S3ObjectExerciseTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.bucket = Path(temporary.name)
        self.scenario = runpy.run_path(str(lab.discover()["s3-001"] / "grade.py"))
        self.scenario["seed"](self.bucket)
        self.policy = {
            "staff": [{"effect": "allow", "action": "read", "folder": "notices"}],
            "batch": [{"effect": "allow", "action": "write", "folder": "output"}],
        }

    def exercise(self):
        return self.scenario["exercise"](self.policy, self.bucket)

    def test_new_output_contents_and_file_evidence(self):
        checks = self.exercise()
        self.assertTrue(all(check.passed and check.evidence for check in checks))
        output = self.bucket / self.scenario["OUTPUT"]
        self.assertEqual(output.read_bytes(), self.scenario["OUTPUT_BODY"])

    def test_missing_report_cannot_pass_even_with_read_denied(self):
        (self.bucket / self.scenario["REPORT"]).unlink()
        checks = self.exercise()
        self.assertEqual([c.status for c in checks], ["error", "passed", "passed"])
        self.assertIn("restricted/monthly.txt", checks[0].evidence)
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(lab.report_checks("s3-001", checks, True), 2)
        report = json.loads(output.getvalue())
        self.assertEqual(report["status"], "error")
        self.assertIsNone(report["checks"][0]["observed"])

    def test_changed_notice_is_an_environment_error(self):
        (self.bucket / self.scenario["NOTICE"]).write_bytes(b"wrong notice")
        checks = self.exercise()
        self.assertEqual([c.status for c in checks], ["passed", "error", "passed"])
        self.assertIn("notices/service.txt", checks[1].evidence)

    def test_changed_seed_data_cannot_redefine_the_expected_notice(self):
        source = lab.discover()["s3-001"]
        scenario = self.bucket / "copy"
        scenario.mkdir()
        shutil.copyfile(source / "grade.py", scenario / "grade.py")
        objects = json.loads((source / "objects.json").read_bytes())
        objects["notices/service.txt"] = "unexpected contents"
        (scenario / "objects.json").write_text(json.dumps(objects), encoding="utf-8")
        settings = scenario / "settings.json"
        settings.write_text(json.dumps(self.policy), encoding="utf-8")
        checks = lab.evaluate(scenario, settings)
        self.assertEqual([check.status for check in checks], ["passed", "error", "passed"])

    def test_stale_output_is_not_counted_as_a_successful_write(self):
        output = self.bucket / self.scenario["OUTPUT"]
        output.write_bytes(self.scenario["OUTPUT_BODY"])
        checks = self.exercise()
        self.assertEqual([c.status for c in checks], ["passed", "passed", "error"])
        self.assertIn("starting state", checks[2].evidence)

    def test_unusable_seed_object_preserves_other_observations(self):
        source = lab.discover()["s3-001"]
        folder = self.bucket / "damaged-copy"
        folder.mkdir()
        shutil.copyfile(source / "grade.py", folder / "grade.py")
        settings = folder / "settings.json"
        settings.write_text(json.dumps(self.policy), encoding="utf-8")
        for index, (key, invalid_body) in enumerate([
            ("restricted/monthly.txt", None), ("notices/service.txt", "\ud800"),
        ]):
            with self.subTest(key=key):
                objects = json.loads((source / "objects.json").read_bytes())
                objects[key] = invalid_body
                (folder / "objects.json").write_text(json.dumps(objects), encoding="utf-8")
                checks = lab.evaluate(folder, settings)
                outcomes = ["passed", "passed", "passed"]
                outcomes[index] = "error"
                self.assertEqual([c.status for c in checks], outcomes)
                self.assertIn(key, checks[index].evidence)
                self.assertIsNone(checks[index].observed)

    def test_denied_batch_creates_no_file(self):
        self.policy["batch"] = []
        self.assertFalse(self.exercise()[2].passed)
        self.assertFalse((self.bucket / self.scenario["OUTPUT"]).exists())

    def test_visible_report_distinguishes_environment_and_policy_failures(self):
        (self.bucket / self.scenario["REPORT"]).unlink()
        self.policy["batch"] = []
        checks = self.exercise()
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(lab.report_checks("s3-001", checks, False), 2)
        self.assertIn("[UNAVAILABLE] Staff read the restricted report", output.getvalue())
        self.assertIn("[FAIL] Batch writes the nightly output", output.getvalue())
        self.assertIn("[PASS] Staff read the notice", output.getvalue())
