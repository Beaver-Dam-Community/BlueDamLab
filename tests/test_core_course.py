import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from itertools import combinations, product
from pathlib import Path
from unittest.mock import patch

import lab
from practice_web import index_page
from scenario_runtime import load_grader


class CoreCourseTest(unittest.TestCase):
    def setUp(self):
        self.full = lab.discover()
        self.core = lab.core_catalog(self.full)
        self.ids = ["iam-001"]

    def test_default_entry_points_share_one_order_and_keep_full_catalog_access(self):
        with tempfile.TemporaryDirectory() as directory:
            workspace = Path(directory) / "unused"
            for options, expected in (([], self.ids), (["--all"], list(self.full))):
                for command in ("list", "status"):
                    output = io.StringIO()
                    with redirect_stdout(output):
                        self.assertEqual(lab.main([command, "--json", *options], workspace=workspace), 0)
                    rows = json.loads(output.getvalue())["scenarios"]
                    self.assertEqual([row["scenario"] for row in rows], expected)
                with patch("practice_web.serve", return_value=0) as serve:
                    self.assertEqual(lab.main(["web", "--classic", *options], workspace=workspace), 0)
                    self.assertEqual(list(serve.call_args.args[0]), expected)
            with patch("practice_web.serve", return_value=0) as serve:
                self.assertEqual(lab.main(["web", "s3-001"], workspace=workspace), 0)
                self.assertIn("s3-002", serve.call_args.args[0])
            self.assertFalse(workspace.exists())

    def test_default_web_opens_the_incident_workspace(self):
        with tempfile.TemporaryDirectory() as directory:
            workspace = Path(directory) / "unused"
            with patch("incident.server.serve", return_value=0) as serve:
                for args in (["web"], ["web", "iam-001"]):
                    self.assertEqual(lab.main(args, workspace=workspace), 0)
                    serve.assert_called_with(workspace, 0, iam=len(args) == 2)

    def test_each_case_opens_with_evidence_and_a_worksheet(self):
        page = index_page(self.core, prediction_folders=self.core.values())
        self.assertNotIn("s3-001", page)
        for name, evidence in zip(self.ids, ("08:51",)):
            self.assertIn(evidence, page)
            self.assertIn(f'href="/practice/{name}/predict"', page)
            for material in ("hints.json", "prediction-prompts.json", "cases.json"):
                self.assertTrue((self.core[name] / material).is_file())

    def test_invalid_course_does_not_silently_skip_mistakes(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(lab, "ROOT", Path(directory)):
            file = Path(directory) / "scenarios/core.json"
            file.parent.mkdir()
            for value in ([], ["iam-001", "iam-001"], ["unknown"], [None], "iam-001"):
                file.write_text(json.dumps(value), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "core.json"):
                    lab.core_catalog(self.full)

    def test_recovery_requires_matching_readback_and_preserved_history(self):
        grade = load_grader(self.full["recovery-001"])["grade"]
        actions = ("s3:PutObject", "s3:DeleteObject", "s3:DeleteObjectVersion")
        sets = [list(group) for size in range(4) for group in combinations(actions, size)]
        for enabled, remove_marker, source, permissions in product(
                (True, False), (True, False), ("unselected", "r41", "r18", "r53"), sets):
            results = grade({"versioning": "enabled" if enabled else "unversioned",
                             "marker_recovery": "remove-marker" if remove_marker else "repeat-delete",
                             "restore_version": source, "publisher_actions": permissions})
            self.assertEqual([c.passed for c in results],
                             [actions[0] in permissions, actions[2] not in permissions,
                              enabled and source == "r18", actions[1] not in permissions, enabled and remove_marker])
            if enabled and source == "r41":
                self.assertIn("Copied r41 into r62", results[2].evidence)
                self.assertIn("notebook=8, folder=2", results[2].evidence)

    def test_removing_early_cleanup_exposes_a_missing_receipt_deadline(self):
        folder = self.full["retention-001"]
        grader = load_grader(folder)
        settings = json.loads((folder / "starter.json").read_bytes())
        self.assertEqual(sum(c.passed for c in grader["grade"](settings)), 3)
        settings["rules"]["seasonal-cleanup"]["enabled"] = False
        failures = [c for c in grader["grade"](settings) if not c.passed]
        self.assertEqual([c.observed for c in failures], ["some eligible"])
        events = {e["eventID"]: e["decision"] for e in map(json.loads, grader["event_log"](settings).splitlines())}
        self.assertEqual(events["receipt-settled"], "eligible")
        self.assertEqual(events["receipt-pending"], "retained")
        settings["rules"]["receipts"]["prefix"] = "receipts/"
        self.assertTrue(all(c.passed for c in grader["grade"](settings)))
