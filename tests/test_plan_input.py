import copy
import io
import json
import shutil
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import lab
from plan_input import plan_output


class LocalPlanTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.src = self.root / "proposed plan.json"
        self.catalog = lab.discover()
        self.name = "security_groups"
        snapshot = self.catalog["network-001"] / "security-groups.json"
        self.settings = json.loads(snapshot.read_bytes())
        self.plan = {
            "format_version": "1.2", "complete": True, "errored": False,
            "planned_values": {"outputs": {self.name: {"sensitive": False, "value": self.settings}}},
            "output_changes": {self.name: {"actions": ["create"], "after": self.settings,
                                           "after_unknown": False, "after_sensitive": False}},
        }

    def invoke(self, *args):
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            code = lab.main(args, workspace=self.root / "untouched")
        self.assertFalse((self.root / "untouched").exists())
        return code, out.getvalue()

    def test_grade_record_and_replay_read_only_the_selected_root_output(self):
        self.plan["planned_values"]["outputs"]["other"] = {"sensitive": True, "value": "unrelated-fixture"}
        self.src.write_text(json.dumps(self.plan), encoding="utf-16")
        with patch.object(lab.subprocess, "run", side_effect=AssertionError("Unexpected subprocess")):
            code, page = self.invoke("grade", "network-001", "--plan", str(self.src), "--html", "--compare")
            self.assertEqual(code, 1)
            self.assertIn("2 of 4 checks passed", page)
            self.assertIn("proposed plan.json", page)
            self.assertNotIn("unrelated-fixture", page)
            code, body = self.invoke("record", "network-001", "--plan", str(self.src))
            self.assertEqual(code, 0)
            record = json.loads(body)
            self.assertEqual(record["settings"], self.settings)
            self.assertNotIn("unrelated-fixture", body)
            saved = self.root / "submission.json"
            saved.write_text(body, encoding="utf-8")
            self.assertEqual(self.invoke("replay", str(saved))[0], 0)
            self.assertEqual(self.invoke("grade", "network-001", "--plan", str(self.src), "--bucket-arn", "wrong")[0], 2)
            self.assertEqual(self.invoke("grade", "ami-001", "--plan", str(self.src))[0], 2)

    def test_incomplete_sensitive_and_ambiguous_plans_report_no_grade(self):
        changes = [
            (("format_version",), "2.0"), (("complete",), False), (("errored",), True),
            (("planned_values", "outputs", self.name, "sensitive"), True),
            (("output_changes", self.name, "after_sensitive"), {"key": [False, True]}),
            (("output_changes", self.name, "after_unknown"), [{"GroupId": True}]),
            (("output_changes", self.name, "after_unknown"), "false"),
            (("output_changes", self.name, "actions"), ["delete"]),
            (("output_changes", self.name, "after"), {}), (("output_changes",), {}),
        ]
        for path, changed in changes:
            doc = copy.deepcopy(self.plan)
            branch = doc
            for key in path[:-1]:
                branch = branch[key]
            branch[path[-1]] = changed
            self.src.write_text(json.dumps(doc), encoding="utf-8")
            with self.subTest(path=path, changed=changed):
                code, body = self.invoke("grade", "network-001", "--plan", str(self.src), "--json")
                self.assertEqual(code, 2)
                self.assertEqual(json.loads(body)["status"], "error")
                self.assertNotIn("checks", json.loads(body))
        with self.assertRaisesRegex(ValueError, "planned_values"):
            plan_output({"format_version": "1.0", "values": {}}, self.name)

    def test_comparison_uses_known_values_from_each_plan(self):
        base = self.root / "earlier.json"
        base.write_text(json.dumps(self.plan), encoding="utf-8")
        self.settings["SecurityGroups"][1]["IpPermissions"] = []
        self.src.write_text(json.dumps(self.plan), encoding="utf-8")
        code, body = self.invoke("grade", "network-001", "--plan", str(self.src), "--compare-to", str(base), "--json")
        self.assertEqual(code, 0)
        report = json.loads(body)
        self.assertEqual(report["baseline_file"], base.name)
        self.assertEqual(report["plan_file"], self.src.name)
        self.assertEqual([c["saved"]["status"] for c in report["checks"]], ["passed", "passed", "failed", "failed"])
        self.plan["output_changes"][self.name]["after_unknown"] = True
        base.write_text(json.dumps(self.plan), encoding="utf-8")
        code, body = self.invoke("grade", "network-001", "--plan", str(self.src), "--compare-to", str(base), "--json")
        self.assertEqual(code, 2)
        self.assertIn("earlier.json", json.loads(body)["message"])

    @unittest.skipUnless(shutil.which("terraform"), "optional local Terraform")
    def test_fresh_output_from_both_real_terraform_modules_can_be_graded_and_replayed(self):
        for name, kind in (("s3-001", "iam-policies"), ("s3-002", "iam-policies"), ("network-001", "settings")):
            with self.subTest(scenario=name):
                source = self.catalog[name] / "starter.json"
                code, body = self.invoke("preview", name, "--settings", str(source), "--plan-json")
                self.assertEqual(code, 0)
                self.src.write_text(body, encoding="utf-8")
                code, report = self.invoke("grade", name, "--plan", str(self.src), "--compare", "--json")
                self.assertEqual(code, 1)
                for check in json.loads(report)["checks"]:
                    self.assertEqual(check["observed"], check["starter"]["observed"])
                code, body = self.invoke("record", name, "--plan", str(self.src))
                self.assertEqual(code, 0)
                self.assertEqual(json.loads(body)["input"]["kind"], kind)
                self.src.write_text(body, encoding="utf-8")
                self.assertEqual(self.invoke("replay", str(self.src))[0], 0)
