"""Compare exported grades with a new offline evaluation of the same inputs."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from copy import deepcopy
from pathlib import Path

import lab
from incident import iam
from incident.recovery import Recovery
from incident.trail import Trail


class ReviewComparison(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.path = root / "downloaded report.json"
        case = iam.case_file(19)
        draft = iam.initial(case)
        self.iam = dict(scenario="iam-001", seed=19, draft=draft, report=iam.grade(case, draft))
        s3 = Recovery(root, demo=True)
        view = s3.action(dict(action="grade", value="", attempt=1, revision=0))
        self.s3 = dict(view, scenario="s3-003", schema="bluedamlab.s3.v1")
        trail = Trail(root, demo=True)
        view = trail.action(dict(action="grade", attempt=1, revision=0, draft=trail.state()["draft"]))
        self.trail = dict(view, scenario="trail-001", mode="local", schema="bluedamlab.trail.v1")

    def run_review(self, record, status, *, compare=True, text=False):
        self.path.write_text(json.dumps(record), encoding="utf-8")
        before = self.path.read_bytes()
        args = ["review", str(self.path)]
        if compare:
            args.append("--compare")
        if not text:
            args.append("--json")
        with redirect_stdout(io.StringIO()) as stdout:
            self.assertEqual(lab.main(args), status)
        self.assertEqual(before, self.path.read_bytes())
        return stdout.getvalue() if text else json.loads(stdout.getvalue())

    def test_match_is_separate_from_passing_and_ignores_snapshot_times(self):
        self.s3["report"]["checked"] = self.s3["report"]["inventory"]["observed"] = "2001-01-01T00:00:00Z"
        self.trail["report"]["checked"] = "2002-01-01T00:00:00Z"
        for record in (self.iam, self.s3, self.trail):
            with self.subTest(scenario=record["scenario"]):
                result = self.run_review(record, 1)
                self.assertEqual(result["comparison"], {"matches": True, "differences": []})
                self.assertFalse(result["passed"])
                self.assertEqual(result["score"], record["report"]["score"])
                self.assertNotIn("comparison", self.run_review(record, 1, compare=False))
                self.assertIn("Saved grade matches", self.run_review(record, 1, text=True))

    def test_same_score_can_hide_different_decisions_and_data_types(self):
        for record in (self.iam, self.s3, self.trail):
            with self.subTest(scenario=record["scenario"]):
                altered = deepcopy(record)
                row = altered["report"]["checks"][0]
                row["passed"] = int(row["passed"])
                result = self.run_review(altered, 3)
                self.assertEqual(result["comparison"], {"matches": False, "differences": ["checks"]})
                self.assertEqual(result["score"], record["report"]["score"])
                self.assertIn("checks", self.run_review(altered, 3, text=True))

    def test_replayed_audit_pass_cannot_hide_an_inconsistent_saved_grade(self):
        self.trail["draft"].update(read=True, write=True, event="EV-103", cause="read")
        result = self.run_review(self.trail, 3)
        self.assertTrue(result["passed"])
        self.assertIn("results", result["comparison"]["differences"])
        self.assertIn("score", result["comparison"]["differences"])
        result.pop("comparison")
        self.trail["report"] = result
        self.assertTrue(self.run_review(self.trail, 0)["comparison"]["matches"])

    def test_inconsistent_inventory_and_extra_fields_are_reported(self):
        self.s3["report"]["inventory"]["markers"] = 2
        self.s3["report"]["unexpected"] = True
        comparison = self.run_review(self.s3, 3)["comparison"]
        self.assertEqual(comparison["differences"], ["inventory", "unexpected fields"])

    def test_ambiguous_inputs_and_live_results_are_not_compared(self):
        for invalid in ([], {}, dict(self.iam, report=None), dict(self.iam, console={}),
                        dict(self.iam, live={"phase": "complete"}), dict(self.s3, mode="aws"),
                        dict(self.trail, mode="aws"), dict(self.trail, schema="future")):
            result = self.run_review(invalid, 2)
            self.assertEqual(result["status"], "error")
            self.assertNotIn("score", result)
        self.assertIn("TRAIL-001", self.run_review({}, 2, compare=False)["message"])
