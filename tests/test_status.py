import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import lab


class ProgressTest(unittest.TestCase):
    def overview(self, workspace):
        out = io.StringIO()
        with redirect_stdout(out):
            code = lab.main(["status", "--all"], workspace=workspace)
        return code, out.getvalue().splitlines()

    def test_new_workspace_is_not_created_by_reading_progress(self):
        with tempfile.TemporaryDirectory() as directory:
            workspace = Path(directory) / "attempts"
            code, rows = self.overview(workspace)
            self.assertEqual(code, 0)
            self.assertEqual(rows, [f"{name} | not started" for name in lab.discover()])
            self.assertFalse(workspace.exists())

    def test_json_catalog_links_are_portable_and_listing_never_loads_a_grader(self):
        out = io.StringIO()
        with patch("scenario_runtime.runpy.run_path", side_effect=AssertionError("Listing ran a grader")):
            with redirect_stdout(out):
                self.assertEqual(lab.main(["list", "--all", "--json"]), 0)
        report = json.loads(out.getvalue())
        self.assertEqual(report["mode"], "local")
        catalog = lab.discover()
        self.assertEqual([r["scenario"] for r in report["scenarios"]], list(catalog))
        for row in report["scenarios"]:
            with self.subTest(scenario=row["scenario"]):
                self.assertEqual(row["difficulty"], catalog[row["scenario"]].parent.name)
                for field in ("brief", "walkthrough"):
                    self.assertFalse(Path(row[field]).is_absolute())
                    self.assertNotIn("\\", row[field])
                    self.assertTrue((lab.ROOT / row[field]).is_file())
                heading = (lab.ROOT / row["brief"]).read_text(encoding="utf-8").splitlines()[0]
                self.assertEqual(heading, "# " + row["title"])

    def test_html_workspace_expands_briefs_without_starting_exercises(self):
        with tempfile.TemporaryDirectory() as directory:
            workspace = Path(directory) / "unused"
            output = io.StringIO()
            with patch.object(lab, "evaluate", side_effect=AssertionError("Unexpected grade")), redirect_stdout(output):
                self.assertEqual(lab.main(["status", "--all", "--html"], workspace=workspace), 0)
            page = output.getvalue()
            self.assertTrue(page.startswith('<!doctype html><html lang="en">'))
            self.assertEqual(page.count('<details class="attempt">'), len(lab.discover()))
            self.assertIn("0 of ", page)
            self.assertIn("python lab.py start s3-001", page)
            self.assertIn("download <code>release/catalog.csv</code>", page)
            self.assertFalse(workspace.exists())

    def test_html_workspace_includes_independent_grades_and_a_damaged_attempt(self):
        with tempfile.TemporaryDirectory() as directory:
            workspace = Path(directory)
            for scenario in ("s3-001", "logs-001", "share-001"):
                with redirect_stdout(io.StringIO()):
                    self.assertEqual(lab.main(["start", scenario], workspace=workspace), 0)
            folder = lab.discover()["logs-001"]
            correct = json.loads((folder / "cases.json").read_bytes())["Copy only the support fields"]["settings"]
            (workspace / "logs-001/settings.json").write_text(json.dumps(correct), encoding="utf-8")
            (workspace / "share-001/settings.json").write_bytes(b"{")
            output = io.StringIO()
            with patch.object(lab, "evaluate", wraps=lab.evaluate) as evaluated, redirect_stdout(output):
                self.assertEqual(lab.main(["status", "--all", "--html"], workspace=workspace), 2)
            self.assertEqual(evaluated.call_count, 3)
            page = output.getvalue()
            self.assertIn("logs-001 · Passed · 5/5 checks passed", page)
            self.assertIn("s3-001 · In progress · 2/3 checks passed", page)
            self.assertIn("share-001 · Unavailable", page)
            self.assertIn("Staff read the restricted report", page)
            self.assertIn("Record 2: session_token omitted.", page)
            self.assertIn("Invalid JSON in settings.json", page)
            self.assertIn("1 in progress · 1 unavailable", page)
            order = [page.index(text) for text in ("share-001 · Unavailable", "s3-001 · In progress",
                                                   "logs-001 · Passed", "ami-001 · Not started")]
            self.assertEqual(order, sorted(order))

    def test_json_status_preserves_partial_grades_and_per_scenario_errors(self):
        with tempfile.TemporaryDirectory() as directory:
            workspace = Path(directory)
            for scenario in ("ami-001", "s3-001", "share-001"):
                with redirect_stdout(io.StringIO()):
                    self.assertEqual(lab.main(["start", scenario], workspace=workspace), 0)
            (workspace / "share-001/settings.json").write_bytes(b"{")
            real_evaluate = lab.evaluate

            def evaluate(folder, settings):
                if folder.name == "ami-001":
                    return [lab.Check("Available sample", "allow", "allow", ""),
                            lab.Check("Missing sample", "deny", None, "Restore the catalog.")]
                return real_evaluate(folder, settings)

            out = io.StringIO()
            with patch.object(lab, "evaluate", side_effect=evaluate), redirect_stdout(out):
                self.assertEqual(lab.main(["status", "--all", "--json"], workspace=workspace), 2)
            rows = {r["scenario"]: r for r in json.loads(out.getvalue())["scenarios"]}
            self.assertEqual(rows["s3-001"]["status"], "in_progress")
            self.assertEqual(rows["s3-001"]["summary"]["passed"], 2)
            self.assertEqual(rows["ami-001"]["status"], "unavailable")
            self.assertEqual(rows["ami-001"]["summary"], {"total": 2, "passed": 1, "failed": 0, "unavailable": 1})
            self.assertIn("Invalid JSON", rows["share-001"]["message"])
            self.assertNotIn("summary", rows["share-001"])
            self.assertEqual(rows["oidc-001"], {"scenario": "oidc-001", "status": "not_started"})

    def test_progress_uses_current_settings_and_keeps_other_results_on_error(self):
        with tempfile.TemporaryDirectory() as directory:
            workspace = Path(directory)
            for scenario in ("iam-001", "network-001"):
                with redirect_stdout(io.StringIO()):
                    self.assertEqual(lab.main(["start", scenario], workspace=workspace), 0)
            code, initial = self.overview(workspace)
            self.assertEqual(code, 0)
            self.assertIn("iam-001 | in progress | 4/6 checks passed", initial)
            network = workspace / "network-001" / "settings.json"
            network.write_bytes(b"{")
            iam = workspace / "iam-001" / "settings.json"
            fixed = json.loads(iam.read_bytes())
            fixed["policies"]["shift-handover"] = ["view-status"]
            fixed["assignments"]["release-operator"].remove("access-desk")
            saved = json.dumps(fixed).encode()
            iam.write_bytes(saved)
            code, after_edit = self.overview(workspace)
            self.assertEqual(code, 2)
            self.assertIn("iam-001 | passed | 6/6 checks passed", after_edit)
            self.assertTrue(any(row.startswith("network-001 | unavailable | Invalid JSON") for row in after_edit))
            self.assertIn("s3-001 | not started", after_edit)
            self.assertEqual(iam.read_bytes(), saved)
            self.assertEqual(network.read_bytes(), b"{")
