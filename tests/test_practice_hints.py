import io
import json
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

import lab
from grade_record import make_record
from grading import build_report
from report_html import grade_page


class PracticeHintsTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.folder = lab.discover()["s3-002"]
        self.cases = json.loads((self.folder / "cases.json").read_bytes())
        self.settings = self.root / "policy.json"

    def hint(self, case, step):
        self.settings.write_text(json.dumps(self.cases[case]["settings"]), encoding="utf-8")
        out = io.StringIO()
        with redirect_stdout(out):
            status = lab.main(["hint", "s3-002", "--settings", str(self.settings), "--step", str(step)],
                              workspace=self.root / "unused")
        self.assertEqual(status, 0)
        self.assertFalse((self.root / "unused").exists())
        return out.getvalue()

    def test_equal_scores_get_different_hints_and_failed_writes_get_their_own_clue(self):
        first = self.hint("First exercise solution needs readback", 1)
        second = self.hint("First exercise solution needs readback", 2)
        broad = self.hint("Wildcard read exposes the report", 1)
        missing = self.hint("No write leaves no fresh output", 1)
        self.assertIn("Which role has to reopen", first)
        self.assertNotIn("Which part of the request", first)
        self.assertIn("Which part of the request", second)
        self.assertIn("outside the output folder", broad)
        self.assertIn("Was a fresh file available", missing)
        self.assertNotIn("Which role has to reopen", missing)
        self.assertIn("All checks passed", self.hint("Read back only the output", 2))

    def test_optional_hints_do_not_change_recorded_evidence_or_block_html_grading(self):
        copy = self.root / "s3-002"
        shutil.copytree(self.folder, copy)
        starter = json.loads((copy / "starter.json").read_bytes())
        before = make_record(copy, starter, lab.evaluate)
        hints = copy / "hints.json"
        hints.write_text('{"misspelled check": {}}', encoding="utf-8")
        self.assertEqual(make_record(copy, starter, lab.evaluate), before)
        report = build_report(copy.name, lab.evaluate(copy, copy / "starter.json"))
        page = grade_page(report, "Readback", folder=copy)
        self.assertIn("4 of 5 checks passed", page)
        self.assertIn("Extra hints unavailable", page)
        with self.assertRaisesRegex(ValueError, "Unknown check"):
            lab.verify_scenario(copy, lab.evaluate)
