import copy
import io
import json
import shutil
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import lab
from grade_record import make_record, replay_record


class GradeRecordTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.temp = Path(temp.name)
        self.catalog = lab.discover()
        self.folder = self.catalog["s3-001"]
        self.starter = self.folder / "starter.json"

    def invoke(self, *args):
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = lab.main(args, workspace=self.temp / "unused")
        self.assertFalse((self.temp / "unused").exists())
        return code, stdout.getvalue(), stderr.getvalue()

    def test_all_exercises_reproduce_the_ordinary_starter_grade(self):
        for scenario, folder in self.catalog.items():
            with self.subTest(scenario=scenario):
                starter = folder / "starter.json"
                code, output, _ = self.invoke("record", scenario, "--settings", str(starter))
                self.assertEqual(code, 0)
                record = json.loads(output)
                actual = lab.build_report(scenario, lab.evaluate(folder, starter))
                self.assertEqual(record["grade"], actual)
                file = self.temp / "my grade.json"
                file.write_text(output, encoding="utf-16")
                code, result, _ = self.invoke("replay", str(file), "--json")
                self.assertEqual(code, 0)
                self.assertEqual(json.loads(result), {"scenario": scenario, "settings_match": True,
                                 "grade_matches": True, "changed_checks": [], "grade": actual})

    def test_changed_settings_or_recorded_results_are_reported_independently(self):
        record = make_record(self.folder, json.loads(self.starter.read_bytes()), lab.evaluate)
        edited = copy.deepcopy(record)
        edited["settings_sha256"] = "0" * 64
        result = replay_record(edited, self.catalog, lab.evaluate)
        self.assertFalse(result["settings_match"])
        self.assertTrue(result["grade_matches"])
        edited = copy.deepcopy(record)
        edited["grade"]["checks"][0]["passed"] = int(edited["grade"]["checks"][0]["passed"])
        file = self.temp / "edited.json"
        file.write_text(json.dumps(edited), encoding="utf-8")
        code, output, _ = self.invoke("replay", str(file))
        self.assertEqual(code, 1)
        self.assertIn("Record differs", output)
        self.assertIn("Changed check: " + record["grade"]["checks"][0]["name"], output)
        self.assertEqual(replay_record(edited, self.catalog, lab.evaluate)["grade"], record["grade"])

    def test_replay_observes_changes_to_installed_fixture(self):
        folder = self.temp / self.folder.name
        shutil.copytree(self.folder, folder)
        record = make_record(folder, json.loads(self.starter.read_bytes()), lab.evaluate)
        (folder / "objects.json").write_text("{}", encoding="utf-8")
        replay = replay_record(record, {folder.name: folder}, lab.evaluate)
        self.assertTrue(replay["settings_match"])
        self.assertFalse(replay["grade_matches"])
        self.assertTrue(replay["changed_checks"])
        self.assertEqual(replay["grade"]["status"], "error")

    def test_native_s3_records_preserve_the_expected_bucket(self):
        bucket = "arn:aws:s3:::project-record-example"
        statement = {"Effect": "Allow", "Action": "s3:GetObject", "Resource": bucket + "/notices/*"}
        policy = {"Version": "2012-10-17", "Statement": statement}
        source = self.temp / "policies.json"
        source.write_text(json.dumps({"staff": policy, "batch": policy}), encoding="utf-8")
        code, body, _ = self.invoke("record", "s3-001", "--iam-policies", str(source), "--bucket-arn", bucket)
        self.assertEqual(code, 0)
        record = json.loads(body)
        self.assertEqual(record["input"], {"kind": "iam-policies", "bucket_arn": bucket})
        self.assertTrue(replay_record(record, self.catalog, lab.evaluate)["grade_matches"])
        self.assertEqual(self.invoke("record", "s3-001", "--settings", str(self.starter), "--bucket-arn", bucket)[0], 2)

    def test_malformed_records_cannot_select_files_or_modules_outside_the_catalog(self):
        record = make_record(self.folder, json.loads(self.starter.read_bytes()), lab.evaluate)
        for changes in ({"format": 1}, {"scenario": "../s3-001"}, {"scenario": []}, {"path": "../grade.py"},
                        {"settings_sha256": None}, {"grade": {"checks": [{}]}},
                        {"input": {"kind": "settings", "bucket_arn": "unexpected"}}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                replay_record({**record, **changes}, self.catalog, lab.evaluate)

    def test_overflowing_json_numbers_get_an_input_error_before_grading_or_recording(self):
        path = self.temp / "range.json"
        path.write_text('{"unbounded": 1e999}', encoding="utf-8")
        for action in ("grade", "record"):
            with self.subTest(action=action):
                code, _, error = self.invoke(action, "s3-001", "--settings", str(path))
                self.assertEqual(code, 2)
                self.assertIn("outside the supported numeric range", error)
