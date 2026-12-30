import io
import json
import runpy
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import lab


class AuditCollectionTest(unittest.TestCase):
    def test_damaged_evidence_is_unavailable_for_only_the_affected_decisions(self):
        source = lab.discover()["trail-001"]
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory) / "trail-001"
            shutil.copytree(source, folder)
            fixture = folder / "events.json"
            records = json.loads(fixture.read_bytes())
            records["claim-read"]["eventID"] = records["archive-read"]["eventID"]
            records["claim-write"]["readOnly"] = 0
            fixture.write_text(json.dumps(records), encoding="utf-8")
            checks = lab.evaluate(folder, folder / "starter.json")
            self.assertEqual([row.status for row in checks], ["passed", "error", "error", "error", "passed", "failed"])
            self.assertIn("ledger-201", checks[0].evidence)
            self.assertIn("claim-write", checks[2].evidence)
            self.assertIn("No configured ARN prefix matched", checks[4].evidence)
            with redirect_stdout(io.StringIO()) as output:
                with self.assertRaisesRegex(ValueError, "Cannot export the complete replay"):
                    lab.preview(folder, folder / "starter.json", events=True)
            self.assertEqual(output.getvalue(), "")
            fixture.unlink()
            checks = lab.evaluate(folder, folder / "starter.json")
            self.assertEqual([row.status for row in checks], ["error"] * 5 + ["failed"])

    def test_export_contains_only_the_matching_original_records(self):
        folder = lab.discover()["trail-001"]
        source = json.loads((folder / "events.json").read_bytes())
        cases = json.loads((folder / "cases.json").read_bytes())
        with tempfile.TemporaryDirectory() as directory:
            settings = Path(directory) / "settings.json"
            for policy, selected in [
                (cases["Claims folder selected exactly"]["settings"], ["trail-change", "claim-read", "claim-write"]),
                ({"management_writes": False, "object_activity": [], "object_arn_prefixes": []}, []),
            ]:
                settings.write_text(json.dumps(policy), encoding="utf-8")
                with redirect_stdout(io.StringIO()) as output:
                    code = lab.main(["preview", "trail-001", "--events", "--settings", str(settings)])
                self.assertEqual(code, 0)
                rows = [json.loads(line) for line in output.getvalue().splitlines()]
                self.assertEqual(rows, [source[key] for key in selected])

    def test_the_grade_checks_the_saved_record_itself(self):
        folder = lab.discover()["trail-001"]
        scenario = runpy.run_path(str(folder / "grade.py"))
        original = scenario["collect"]

        def incomplete(settings, journal):
            result = original(settings, journal)
            journal.write_text("", encoding="utf-8")
            return result

        with patch.dict(scenario["grade"].__globals__, collect=incomplete):
            checks = scenario["grade"](json.loads((folder / "starter.json").read_bytes()))
        self.assertEqual(checks[0].status, "error")
        self.assertIn("ledger-201", checks[0].evidence)
        self.assertEqual(checks[3].status, "passed")
