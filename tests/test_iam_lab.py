import csv
import io
import json
import runpy
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

import lab
from grading import build_report
from practice_hints import hints_for_report
from predictions import compare_predictions, prediction_prompts


FOLDER = lab.discover()["iam-001"]
grade = runpy.run_path(str(FOLDER / "grade.py"))["grade"]


class SeparationOfDutiesTest(unittest.TestCase):
    def starter(self):
        return json.loads((FOLDER / "starter.json").read_text(encoding="utf-8"))

    def test_starter_shows_all_grants_and_both_unwanted_operations(self):
        results = {check.name: check for check in grade(self.starter())}
        self.assertEqual({name for name, check in results.items() if not check.passed},
                         {"release-operator / update-access", "access-owner / publish-release"})
        self.assertEqual(results["release-operator / publish-release"].evidence,
                         "Granted by release-desk, shift-handover.")

    def test_two_policy_structures_preserve_the_same_duties(self):
        shared_read = self.starter()
        shared_read["assignments"]["release-operator"].remove("access-desk")
        shared_read["policies"]["shift-handover"] = ["view-status"]
        split = self.starter()
        for role, desk in [("release-operator", "release-desk"), ("access-owner", "access-desk")]:
            split["policies"][desk].append("view-status")
            split["assignments"][role] = [desk]
        for settings in (shared_read, split):
            with self.subTest(settings=settings):
                self.assertTrue(all(check.passed for check in grade(settings)))

    def test_preview_rechecks_recorded_activity_and_grade_covers_unobserved_duties(self):
        original = (FOLDER / "handover.csv").read_bytes()
        events = list(csv.DictReader(io.StringIO(original.decode("utf-8"))))
        settings = self.starter()
        starter_checks = {c.name: c for c in grade(settings)}
        for event in events:
            name = f"{event['role']} / {event['action']}"
            self.assertEqual(event["decision"], starter_checks[name].observed)
        recorded = {(e["role"], e["action"]) for e in events}
        self.assertNotIn(("access-owner", "publish-release"), recorded)
        self.assertNotIn(("access-owner", "view-status"), recorded)
        self.assertFalse(starter_checks["access-owner / publish-release"].passed)
        self.assertTrue(starter_checks["access-owner / view-status"].passed)

        settings["policies"]["shift-handover"] = ["view-status"]
        decision = next(c for c in grade(settings) if c.name == "release-operator / update-access")
        self.assertEqual(decision.evidence, "Granted by access-desk.")
        self.assertFalse(decision.passed)
        settings["assignments"]["release-operator"].remove("access-desk")
        settings["policies"]["spare"] = ["update-access"]
        with tempfile.TemporaryDirectory() as temporary:
            file = Path(temporary) / "edited settings.json"
            file.write_text(json.dumps(settings), encoding="utf-8")
            output = io.StringIO()
            with redirect_stdout(output):
                code = lab.main(["preview", "iam-001", "--access", "--settings", str(file)],
                                workspace=Path(temporary) / "unused")
            self.assertEqual(code, 0)
            lines = output.getvalue().splitlines()
            self.assertIn("shift-handover | release-operator, access-owner | view-status", lines)
            self.assertIn("spare | (unassigned) | update-access", lines)
            self.assertIn("08:51:00 | release-operator / update-access | allow -> deny", lines)
            self.assertEqual(sum("allow -> allow" in line for line in lines), 3)
            self.assertTrue(all(c.passed for c in lab.evaluate(FOLDER, file)))
        self.assertEqual((FOLDER / "handover.csv").read_bytes(), original)

    def test_removing_shared_access_breaks_both_status_reads(self):
        settings = self.starter()
        settings["assignments"] = {"release-operator": ["release-desk"], "access-owner": ["access-desk"]}
        self.assertEqual([c.name for c in grade(settings) if not c.passed],
                         ["release-operator / view-status", "access-owner / view-status"])

    def test_equal_score_handovers_have_different_failures_and_independent_repairs(self):
        weekend = json.loads((FOLDER / "weekend-cover.json").read_bytes())
        weekday = json.loads((FOLDER / "weekday-return.json").read_bytes())
        def failures(settings):
            results = grade(settings)
            report = build_report(FOLDER.name, results)
            answers = {c.name: c.observed for c in results}
            self.assertEqual(compare_predictions(prediction_prompts(FOLDER), answers, report)["matched"], 6)
            failed = {c.name for c in results if not c.passed}
            self.assertEqual(set(hints_for_report(FOLDER, report)), failed)
            return failed
        self.assertEqual(failures(weekend), {"release-operator / update-access"})
        self.assertEqual(failures(weekday), {"release-operator / publish-release"})
        weekend["assignments"]["release-operator"].remove("coverage")
        self.assertEqual(failures(weekend), {"release-operator / update-access"})
        weekend["assignments"]["release-operator"].remove("handover-notes")
        weekday["assignments"]["release-operator"].append("release-desk")
        self.assertEqual(failures(weekend), set())
        self.assertEqual(failures(weekday), set())

    def test_a_broken_reference_or_unknown_action_cannot_be_scored_as_a_denial(self):
        for group, name, value in [
            ("assignments", "release-operator", ["retired-policy"]),
            ("assignments", "access-owner", [{}]),
            ("policies", "access-desk", ["veiw-status"]),
            ("policies", "release-desk", "publish-release"),
        ]:
            settings = self.starter()
            settings[group][name] = value
            with self.subTest(group=group, name=name), self.assertRaises(ValueError):
                grade(settings)
