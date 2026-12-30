import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

import lab
from grading import Check, Operation, build_report
from report_html import grade_page


class HtmlReportTest(unittest.TestCase):
    def run_html(self, *args):
        out = io.StringIO()
        with redirect_stdout(out):
            code = lab.main(["grade", *args, "--html"])
        page = out.getvalue()
        self.assertTrue(page.startswith('<!doctype html><html lang="en">'))
        return code, page

    def test_starter_reports_match_their_grades_across_the_catalog(self):
        for scenario, folder in lab.discover().items():
            with self.subTest(scenario=scenario):
                settings = folder / "starter.json"
                checks = lab.evaluate(folder, settings)
                code, page = self.run_html(scenario, "--settings", str(settings), "--compare")
                self.assertEqual(code, 1)
                self.assertEqual(page.count("<article>"), len(checks))
                self.assertEqual(page.count("<details open>"), sum(not c.passed for c in checks))
                self.assertIn(f"{sum(c.passed for c in checks)} of {len(checks)} checks passed", page)
                self.assertIn("Compared with starter settings", page)

    def test_saved_comparison_and_error_pages(self):
        folder = lab.discover()["s3-001"]
        case = json.loads((folder / "cases.json").read_bytes())["Staff can read only notices"]
        with tempfile.TemporaryDirectory() as directory:
            settings = Path(directory) / "review.json"
            settings.write_text(json.dumps(case["settings"]), encoding="utf-8")
            code, page = self.run_html("s3-001", "--settings", str(settings), "--compare-to", str(folder / "starter.json"))
            self.assertEqual(code, 0)
            self.assertIn("Compared with starter.json", page)
            self.assertIn("<dt>Saved</dt><dd>allow</dd>", page)
            self.assertIn("Saved evidence", page)
            self.assertEqual(page.count("<details open>"), 1)
            self.assertIn("3 of 3 checks passed", page)
            settings.write_bytes(b"{")
            code, page = self.run_html("s3-001", "--settings", str(settings))
            self.assertEqual(code, 2)
            self.assertIn("Unable to grade", page)
            self.assertIn("Invalid JSON in review.json", page)
            self.assertNotIn("<article>", page)

    def test_unavailable_checks_and_unusual_labels_are_text(self):
        operation = Operation("Night & day", "Read", "<note>")
        check = Check("Review <notice>", "allow", None, "Restore the file.", "Missing <notice>.", operation)
        page = grade_page(build_report("sample", [check]), "A <local> grade")
        self.assertIn("0 failed · 1 unavailable", page)
        self.assertIn("<details open>", page)
        self.assertIn("<dt>Observed</dt><dd>Unavailable</dd>", page)
        self.assertIn("Night &amp; day &rarr; Read &rarr; <code>&lt;note&gt;</code>", page)
        self.assertIn("Missing &lt;notice&gt;.", page)
        self.assertNotIn("<notice>", page)

    def test_access_overview_links_only_measured_operations_to_their_evidence(self):
        folder = lab.discover()["oidc-001"]
        _, page = self.run_html("oidc-001", "--settings", str(folder / "starter.json"), "--compare")
        self.assertIn("Access decisions", page)
        for number in range(1, 6):
            self.assertIn(f'href="#check-{number}"', page)
            self.assertIn(f'id="check-{number}"', page)
        self.assertNotIn('href="#check-6"', page)
        self.assertIn("Full set of trusted claim values", page)
        self.assertIn("<small>Starter: deny</small>", page)
        folder = lab.discover()["ami-001"]
        self.assertNotIn(">Access decisions<", self.run_html("ami-001", "--settings", str(folder / "starter.json"))[1])
