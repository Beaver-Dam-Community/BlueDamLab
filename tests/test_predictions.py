import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
from pathlib import Path

import lab
from grading import build_report
from practice_hints import hints_for_report
from predictions import compare_predictions, prediction_accuracy, prediction_prompts, run_worksheet, verify_predictions


class SoloPredictionTest(unittest.TestCase):
    def setUp(self):
        self.folder = lab.discover()["s3-002"]
        self.prompts = prediction_prompts(self.folder)
        self.checks = lab.evaluate(self.folder, self.folder / "starter.json")
        self.answers = {c.name: c.observed for c in self.checks}
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)

    def command(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = lab.main(list(args), workspace=self.work / "attempts")
        return code, out.getvalue(), err.getvalue()


    def test_carry_a_partial_reports_worksheet_into_nightly_practice(self):
        source = lab.discover()["s3-001"]
        policy = json.loads((source / "starter.json").read_bytes())
        sheet = {"scenario": "s3-001", "settings": policy, "answers": {"Staff read the notice": "deny"},
                 "questions": {"untrusted": "foreign worksheet question"}}
        path = self.work / "earlier.json"
        path.write_text(json.dumps(sheet), encoding="utf-16")
        output = io.StringIO()
        with redirect_stdout(output):
            code = lab.main(["--workspace", str(self.work), "predict", "s3-002", "--from-worksheet", str(path)])
        self.assertEqual(code, 0)
        continued = json.loads(output.getvalue())
        self.assertEqual((continued["scenario"], continued["settings"]), ("s3-002", policy))
        self.assertEqual(continued["answers"]["Staff read the notice"], "deny")
        self.assertEqual(list(continued["answers"].values()).count(None), 4)
        self.assertNotIn("untrusted", continued["questions"])
        self.assertFalse((self.work / ".lab").exists())

    def test_predicting_all_failures_correctly_does_not_improve_the_policy(self):
        grade = build_report(self.folder.name, self.checks)
        result = compare_predictions(self.prompts, self.answers, grade)
        self.assertEqual((result["matched"], result["measured"], result["policy"]["passed"]), (5, 5, 4))
        checks = [replace(c, observed=c.expected) for c in self.checks]
        wrong = {c.name: next(v for v in self.prompts[c.name]["choices"] if v != c.expected) for c in checks}
        result = compare_predictions(self.prompts, wrong, build_report(self.folder.name, checks))
        self.assertEqual((result["matched"], result["measured"], result["policy"]["passed"]), (0, 5, 5))

    def test_missing_evidence_is_excluded_from_prediction_accuracy(self):
        self.checks[0] = replace(self.checks[0], observed=None, evidence="Missing restricted object.")
        result = compare_predictions(self.prompts, self.answers, build_report(self.folder.name, self.checks))
        self.assertEqual((result["matched"], result["measured"], result["policy"]["unavailable"]), (4, 4, 1))
        self.assertIsNone(result["predictions"][0]["matched"])
        self.assertEqual(result["predictions"][0]["evidence"], "Missing restricted object.")
        answers = self.work / "answers.json"
        answers.write_text(json.dumps({"scenario": self.folder.name, "answers": self.answers}), encoding="utf-8")
        out = io.StringIO()
        with redirect_stdout(out):
            code = run_worksheet(self.folder, self.folder / "starter.json", answers, True,
                                 lambda folder, path: self.checks)
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out.getvalue())["measured"], 4)
        unavailable = [replace(c, observed=None) for c in self.checks]
        empty = compare_predictions(self.prompts, self.answers, build_report(self.folder.name, unavailable))
        self.assertEqual(prediction_accuracy(empty), "No measured outcomes were available for comparison.")

    def test_verify_checks_names_and_available_choices(self):
        verify_predictions(self.prompts, self.checks)
        self.prompts["Unknown task"] = next(iter(self.prompts.values()))
        with self.assertRaisesRegex(ValueError, "Unknown prediction check"):
            verify_predictions(self.prompts, self.checks)
        del self.prompts["Unknown task"]
        self.prompts[self.checks[0].name]["choices"] = ["other", "unknown"]
        with self.assertRaisesRegex(ValueError, "among the prediction choices"):
            verify_predictions(self.prompts, self.checks)

    def test_recovery_hints_and_predictions_cover_every_authored_measured_result(self):
        folder = lab.discover()["recovery-001"]
        prompts = prediction_prompts(folder)
        cases = json.loads((folder / "cases.json").read_bytes())
        settings = self.work / "settings.json"
        seen_failures = set()
        for label, case in cases.items():
            if "checks" not in case:
                continue
            with self.subTest(case=label):
                settings.write_text(json.dumps(case["settings"]), encoding="utf-8")
                checks = lab.evaluate(folder, settings)
                grade = build_report(folder.name, checks)
                answers = {c.name: c.observed for c in checks}
                review = compare_predictions(prompts, answers, grade)
                self.assertEqual((review["matched"], review["measured"]), (5, 5))
                hints = hints_for_report(folder, grade)
                self.assertEqual(set(hints), {c.name for c in checks if not c.passed})
                seen_failures.update(hints)
        self.assertEqual(seen_failures, set(prompts))

    def test_cli_worksheet_round_trip_and_invalid_learner_answers(self):
        code, value, _ = self.command("predict", self.folder.name)
        self.assertEqual(code, 0)
        sheet = json.loads(value)
        self.assertEqual(set(sheet["answers"]), set(self.answers))
        self.assertTrue(all(v is None for v in sheet["answers"].values()))
        path = self.work / "answers.json"
        sheet["answers"] = self.answers
        path.write_text(json.dumps(sheet), encoding="utf-16")
        args = ("predict", self.folder.name, "--answers", str(path), "--settings", str(self.folder / "starter.json"))
        code, value, _ = self.command(*args, "--json")
        self.assertEqual((code, json.loads(value)["matched"]), (0, 5))
        self.assertIn("4 of 5 requirements passed", self.command(*args)[1])
        sheet["answers"].pop(next(iter(self.answers)))
        path.write_text(json.dumps(sheet), encoding="utf-8")
        self.assertNotEqual(self.command(*args)[0], 0)
        self.assertIn("every prediction question", "".join(self.command(*args)[1:]))
        self.assertIn("Still unanswered (1 of 5)", "".join(self.command(*args)[1:]))
        self.assertFalse((self.work / "attempts").exists())

    def test_saved_worksheet_keeps_its_policy_when_active_settings_change(self):
        monday = self.folder / "monday-handover.json"
        code, output, _ = self.command("predict", self.folder.name, "--settings", str(monday))
        self.assertEqual(code, 0)
        sheet = json.loads(output)
        self.assertEqual(sheet["settings"], json.loads(monday.read_bytes()))
        sheet["answers"] = {c.name: c.observed for c in lab.evaluate(self.folder, monday)}
        path = self.work / "worksheet.json"
        path.write_text(json.dumps(sheet), encoding="utf-8")
        args = ("predict", self.folder.name, "--answers", str(path), "--json")
        self.assertEqual(self.command("start", self.folder.name)[0], 0)
        saved = json.loads(self.command(*args)[1])
        self.assertEqual((saved["matched"], saved["settings_source"]), (5, "worksheet"))
        tuesday = self.folder / "tuesday-handover.json"
        changed = json.loads(self.command(*args, "--settings", str(tuesday))[1])
        self.assertEqual((changed["policy"]["passed"], changed["settings_source"]), (3, tuesday.name))
        self.assertLess(changed["matched"], 5)
        del sheet["settings"]
        path.write_text(json.dumps(sheet), encoding="utf-8")
        legacy = json.loads(self.command(*args)[1])
        self.assertEqual(legacy["settings_source"], "settings.json")
        self.assertNotEqual(legacy["matched"], saved["matched"])

    def test_retry_worksheet_clears_only_measured_misses_and_keeps_the_policy(self):
        sheet = json.loads(self.command("predict", self.folder.name)[1])
        name = self.checks[0].name
        sheet["answers"] = {**self.answers, name: "allow"}
        path = self.work / "first.json"
        path.write_text(json.dumps(sheet), encoding="utf-8")
        args = ("predict", self.folder.name, "--answers", str(path))
        code, body, _ = self.command(*args, "--retry-missed")
        self.assertEqual(code, 0)
        retry = json.loads(body)
        self.assertEqual(retry, {**sheet, "answers": {**self.answers, name: None}})
        self.assertEqual(json.loads(path.read_bytes()), sheet)
        self.assertFalse((self.work / "attempts").exists())
        out = io.StringIO()
        err = io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            unavailable = [replace(self.checks[0], observed=None), *self.checks[1:]]
            code = run_worksheet(self.folder, self.folder / "starter.json", path, False,
                                 lambda folder, file: unavailable, retry=True)
        self.assertEqual(code, 2)
        self.assertIn("Unmeasured answers were kept", err.getvalue())
        self.assertEqual(json.loads(out.getvalue())["answers"], sheet["answers"])
